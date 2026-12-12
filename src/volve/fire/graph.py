"""An in-memory property graph: labelled nodes, typed directed edges, and indexes."""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from types import MappingProxyType
from typing import TYPE_CHECKING

from .values import distinct_key, plain

if TYPE_CHECKING:
    from .pattern import Label

SCALAR_TYPES = (bool, int, float, Decimal, str, date, datetime)


def _check_name(kind: str, name: object) -> str:
    """Return name if it is a non-empty string; kind names it in the error."""
    if not isinstance(name, str) or not name:
        raise TypeError(f"{kind} must be a non-empty string, got {name!r}")
    return name


def freeze_properties(properties: Mapping[str, object] | None) -> Mapping[str, object]:
    """Validate property values: single scalars only. ``None`` means "absent", as in Cypher."""
    result = {}
    for key, value in (properties or {}).items():
        _check_name("a property key", key)
        if value is None:
            continue
        try:
            value = plain(value)
        except ValueError as error:
            raise ValueError(f"property {key!r}: {error}") from None
        if not isinstance(value, SCALAR_TYPES):
            raise TypeError(f"property {key!r}: {type(value).__name__} values are not supported (scalars only)")
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError(f"property {key!r}: NaN and infinity are not supported")
        if isinstance(value, Decimal) and not value.is_finite():
            raise ValueError(f"property {key!r}: NaN and infinity are not supported")
        result[key] = value
    return MappingProxyType(result)


def _property_keys(properties: Mapping[str, object]) -> dict[str, tuple[object, ...]]:
    """Properties keyed for comparison, so that True, 1 and "1" never compare equal."""
    # Typed keys, so that True, 1 and "1" never compare equal.
    return {key: distinct_key(value) for key, value in properties.items()}


@dataclass(frozen=True, eq=False)
class Node:
    """A graph node: an id, labels and properties."""
    id: str
    labels: frozenset[str]
    properties: Mapping[str, object]

    def __getitem__(self, key: str) -> object:
        return self.properties.get(key)

    def __eq__(self, other: object) -> bool:
        """Same id, labels and properties."""
        if not isinstance(other, Node):
            return NotImplemented
        return (self.id, self.labels) == (other.id, other.labels) and (
            _property_keys(self.properties) == _property_keys(other.properties))

    def __hash__(self) -> int:
        return hash(("node", self.id))


@dataclass(frozen=True, eq=False)
class Edge:
    """A directed, typed edge between two node ids, with properties."""
    id: str
    type: str
    source: str
    target: str
    properties: Mapping[str, object]

    def __getitem__(self, key: str) -> object:
        return self.properties.get(key)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Edge):
            return NotImplemented
        mine = (self.id, self.type, self.source, self.target)
        theirs = (other.id, other.type, other.source, other.target)
        return mine == theirs and _property_keys(self.properties) == _property_keys(other.properties)

    def __hash__(self) -> int:
        return hash(("edge", self.id))


class Graph:
    """A directed multigraph with a label index, a type index and both adjacency lists.

    Nodes and edges are immutable once added. Removal is not supported yet.
    """

    def __init__(self) -> None:
        self._nodes: dict[str, Node] = {}
        self._edges: dict[str, Edge] = {}
        self._by_label: dict[str, list[str]] = {}
        self._by_type: dict[str, list[str]] = {}
        self._out: dict[tuple[str, str], list[str]] = {}
        self._in: dict[tuple[str, str], list[str]] = {}
        self._next_edge = 1
        self._next_node = 1

    def add_node(self, id: str, labels: str | Iterable[str] = (),
                 properties: Mapping[str, object] | None = None) -> Node:
        """Add a node and index it under each label. The id must be new."""
        _check_name("a node id", id)
        if id in self._nodes:
            raise ValueError(f"node {id!r} already exists")
        names = (labels,) if isinstance(labels, str) else tuple(labels)
        labelset = frozenset(_check_name("a label", name) for name in names)
        node = Node(id, labelset, freeze_properties(properties))
        self._nodes[id] = node
        for label in sorted(labelset):
            self._by_label.setdefault(label, []).append(id)
        return node

    def create_node(self, labels: str | Iterable[str] = (), properties: Mapping[str, object] | None = None) -> Node:
        """Add a node with a generated id (``n1``, ``n2``, ...)."""
        while f"n{self._next_node}" in self._nodes:
            self._next_node += 1
        return self.add_node(f"n{self._next_node}", labels, properties)

    def add_edge(self, source: str | Node, type: str, target: str | Node,
                 properties: Mapping[str, object] | None = None, *, id: str | None = None) -> Edge:
        """Add an edge between two existing nodes. Without an id it gets the next free ``e1``, ``e2``, ..."""
        source_id = source.id if isinstance(source, Node) else source
        target_id = target.id if isinstance(target, Node) else target
        for end in (source_id, target_id):
            if end not in self._nodes:
                raise KeyError(f"unknown node {end!r}")
        _check_name("an edge type", type)
        if id is None:
            while f"e{self._next_edge}" in self._edges:
                self._next_edge += 1
            id = f"e{self._next_edge}"
        elif id in self._edges:
            raise ValueError(f"edge {id!r} already exists")
        edge = Edge(_check_name("an edge id", id), type, source_id, target_id, freeze_properties(properties))
        self._edges[edge.id] = edge
        self._by_type.setdefault(type, []).append(edge.id)
        self._out.setdefault((source_id, type), []).append(edge.id)
        self._in.setdefault((target_id, type), []).append(edge.id)
        return edge

    def node(self, id: str) -> Node:
        return self._nodes[id]

    def edge(self, id: str) -> Edge:
        return self._edges[id]

    def nodes(self, label: str | None = None) -> list[Node]:
        if label is None:
            return list(self._nodes.values())
        return [self._nodes[i] for i in self._by_label.get(label, ())]

    def edges(self, type: str | None = None) -> list[Edge]:
        if type is None:
            return list(self._edges.values())
        return [self._edges[i] for i in self._by_type.get(type, ())]

    def outgoing(self, node_id: str, type: str) -> list[Edge]:
        return [self._edges[i] for i in self._out.get((node_id, type), ())]

    def incoming(self, node_id: str, type: str) -> list[Edge]:
        return [self._edges[i] for i in self._in.get((node_id, type), ())]

    def label(self, name: str) -> Label:
        """A label bound to this graph, so that patterns built from it can run themselves."""
        from .pattern import Label
        return Label(name, self)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Graph):
            return NotImplemented
        return self._nodes == other._nodes and self._edges == other._edges

    __hash__ = None  # type: ignore[assignment]

    def __repr__(self) -> str:
        return f"Graph({len(self._nodes)} nodes, {len(self._edges)} edges)"
