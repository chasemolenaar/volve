"""An in-memory property graph: labelled nodes, typed directed edges, and indexes."""

from __future__ import annotations

import math
from collections.abc import Hashable, Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from itertools import count
from types import MappingProxyType
from typing import TYPE_CHECKING, TypeVar

from .helpers import require_name
from .values import Scalar, distinct_key, plain

if TYPE_CHECKING:
    from .pattern import Label

_T = TypeVar("_T")
_K = TypeVar("_K", bound=Hashable)


# freeze_properties({"age": np.int64(30), "nick": None}) -> read-only {"age": 30}
def freeze_properties(properties: Mapping[str, object] | None) -> Mapping[str, object]:
    """Validate and normalize property values. `None` means "absent", as in Cypher, so it is dropped."""
    match properties:
        case None: return MappingProxyType({})
        case _:    checked = {require_name("a property key", key): value for key, value in properties.items()}
    return MappingProxyType({key: _property_value(key, value) for key, value in checked.items() if value is not None})


# _property_value("age", np.int64(30)) -> 30, _property_value("tags", ["a"]) -> TypeError
def _property_value(key: str, value: object) -> object:
    """One property value as stored: a finite scalar of an exact built-in type."""
    try:
        value = plain(value)
    except ValueError as error:
        raise ValueError(f"property {key!r}: {error}") from None

    infinite = f"property {key!r}: NaN and infinity are not supported"
    unsupported = f"property {key!r}: {type(value).__name__} values are not supported (scalars only)"
    match value:
        case float() if not math.isfinite(value): raise ValueError(infinite)
        case Decimal() if not value.is_finite():  raise ValueError(infinite)
        case Scalar():                            return value
        case _:                                   raise TypeError(unsupported)


# _property_keys({"n": 1}) == _property_keys({"n": True}) -> False
def _property_keys(properties: Mapping[str, object]) -> dict[str, tuple[object, ...]]:
    """Properties keyed by kind and value, so that True, 1 and "1" never compare equal."""
    return {key: distinct_key(value) for key, value in properties.items()}


# alice == Node("a", ...) -> True when id, labels and properties all match
def _same_identity(self: Node | Edge, other: object) -> bool:
    """`__eq__` for nodes and edges: same class and the same `_identity()`."""
    if (type(other) is not type(self)): return NotImplemented  # type: ignore[no-any-return]
    else:                               return bool(self._identity() == other._identity())


@dataclass(frozen=True, eq=False)
class Node:
    """A graph node: an id, labels and properties. `node['name']` reads a property (None when absent)."""
    id: str
    labels: frozenset[str]
    properties: Mapping[str, object]

    __eq__ = _same_identity

    def __hash__(self) -> int:                        return hash(("node", self.id))
    def __getitem__(self, key: str) -> object:        return self.properties.get(key)
    def _identity(self) -> tuple[object, ...]:        return (self.id, self.labels, _property_keys(self.properties))


@dataclass(frozen=True, eq=False)
class Edge:
    """A directed, typed edge between two node ids, with properties. `edge['since']` reads a property."""
    id: str
    type: str
    source: str
    target: str
    properties: Mapping[str, object]

    __eq__ = _same_identity

    def __hash__(self) -> int:                        return hash(("edge", self.id))
    def __getitem__(self, key: str) -> object:        return self.properties.get(key)
    def _identity(self) -> tuple[object, ...]:
        return (self.id, self.type, self.source, self.target, _property_keys(self.properties))


# _node_id(alice) -> "a", _node_id("a") -> "a"
def _node_id(end: str | Node) -> str:
    """An edge end given as a node or as its id."""
    match end:
        case Node(): return end.id
        case _:      return end


class Graph:
    """A directed multigraph with a label index, a type index and both adjacency lists.

    Nodes and edges are immutable once added; removal is not supported yet.

        add_node(id, labels, properties)        add a node; the id must be new
        create_node(labels, properties)         add a node with the next free id: n1, n2, ...
        add_edge(source, type, target, ...)     add an edge between existing nodes
        node(id), edge(id)                      look one up by id
        nodes(label), edges(type)               all of them, or those with a label or type
        outgoing(id, type), incoming(id, type)  the edges of a type leaving or entering a node
        label(name)                             a Label bound to this graph, so patterns can run themselves
    """

    __hash__ = None  # type: ignore[assignment]

    def __eq__(self, other: object) -> bool:
        match other:
            case Graph(): return (self._nodes, self._edges) == (other._nodes, other._edges)
            case _:       return NotImplemented

    def __init__(self) -> None:
        self._nodes: dict[str, Node] = {}
        self._edges: dict[str, Edge] = {}
        # Each index maps a key to element ids; the key None lists every node or edge
        self._by_label: dict[str | None, list[str]] = {}
        self._by_type: dict[str | None, list[str]] = {}
        self._out: dict[tuple[str, str], list[str]] = {}
        self._in: dict[tuple[str, str], list[str]] = {}
        self._next_edge = 1
        self._next_node = 1

    def __repr__(self) -> str: return f"Graph({len(self._nodes)} nodes, {len(self._edges)} edges)"

    # Look-ups go through an index of ids: _find(self._out, ("a", "KNOWS"), self._edges) -> [Edge, ...]
    @staticmethod
    def _find(index: Mapping[_K, list[str]], key: _K, elements: Mapping[str, _T]) -> list[_T]:
        return [elements[i] for i in index.get(key, [])]

    def node(self, id: str) -> Node:                           return self._nodes[id]
    def edge(self, id: str) -> Edge:                           return self._edges[id]
    def nodes(self, label: str | None = None) -> list[Node]:   return self._find(self._by_label, label, self._nodes)
    def edges(self, type: str | None = None) -> list[Edge]:    return self._find(self._by_type, type, self._edges)
    def outgoing(self, id: str, type: str) -> list[Edge]:      return self._find(self._out, (id, type), self._edges)
    def incoming(self, id: str, type: str) -> list[Edge]:      return self._find(self._in, (id, type), self._edges)

    def label(self, name: str) -> Label:
        from .pattern import Label
        return Label(name, self)

    # add_node("a", "User", {"name": "Alice"}) -> Node("a", {"User"}, {"name": "Alice"})
    def add_node(self, id: str, labels: str | Iterable[str] = (),
                 properties: Mapping[str, object] | None = None) -> Node:
        """Add a node and index it under each label. The id must be new."""
        require_name("a node id", id)
        if (id in self._nodes): raise ValueError(f"node {id!r} already exists")

        # A single label may be given as a plain string
        match labels:
            case str(): names = [labels]
            case _:     names = list(labels)

        node = Node(id, frozenset(require_name("a label", name) for name in names), freeze_properties(properties))
        self._nodes[id] = node
        for label in [None, *sorted(node.labels)]: self._by_label.setdefault(label, []).append(id)
        return node

    # create_node("User", {"name": "Alice"}) -> Node("n1", {"User"}, {"name": "Alice"})
    def create_node(self, labels: str | Iterable[str] = (), properties: Mapping[str, object] | None = None) -> Node:
        self._next_node = self._first_free("n", self._nodes, self._next_node)
        return self.add_node(f"n{self._next_node}", labels, properties)

    # add_edge("a", "KNOWS", "b") -> Edge("e1", "KNOWS", "a", "b", {})
    def add_edge(self, source: str | Node, type: str, target: str | Node,
                 properties: Mapping[str, object] | None = None, *, id: str | None = None) -> Edge:
        """Add an edge between two existing nodes. Without an id it gets the next free `e1`, `e2`, ..."""
        source_id, target_id = _node_id(source), _node_id(target)
        if any((bad := end) not in self._nodes for end in [source_id, target_id]):
            raise KeyError(f"unknown node {bad!r}")
        require_name("an edge type", type)

        if (id is None):           id = f"e{self._take_edge_number()}"
        elif (id in self._edges):  raise ValueError(f"edge {id!r} already exists")

        edge = Edge(require_name("an edge id", id), type, source_id, target_id, freeze_properties(properties))
        self._edges[edge.id] = edge
        self._by_type.setdefault(None, []).append(edge.id)
        self._by_type.setdefault(type, []).append(edge.id)
        self._out.setdefault((source_id, type), []).append(edge.id)
        self._in.setdefault((target_id, type), []).append(edge.id)
        return edge

    def _take_edge_number(self) -> int:
        self._next_edge = self._first_free("e", self._edges, self._next_edge)
        return self._next_edge

    # _first_free("e", {"e1": ..., "e2": ...}, 1) -> 3
    @staticmethod
    def _first_free(prefix: str, taken: Mapping[str, object], start: int) -> int:
        """The first number from `start` whose id, `prefix` + number, is not taken."""
        return next(n for n in count(start) if f"{prefix}{n}" not in taken)

