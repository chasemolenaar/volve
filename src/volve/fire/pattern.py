"""The pattern language: labels, variables, hops, and immutable query patterns.

    (a := User())['KNOWS':](b := User())[b['age'] > 30, {'name': b['name']}]

`x['R':](y)` follows an edge out of x, `x[:'R'](y)` follows one into x, and `x['R'](y)` ignores
direction. An edge variable `r = Rel('R')` can stand in for the string in all three.

Edge types can also be objects, like labels: with `KNOWS = RelType('KNOWS')`, `x[KNOWS](y)` is a
hop, `KNOWS()` an edge variable, `KNOWS[{'since': 2024}]` a filtered one, `x[A | B](y)` follows
either type and `x[~A](y)` requires that no such edge exists. `x[[A, B]](y)` needs both edges
between the same two nodes.

Ply `>>` splits a chain into stems: `x['R'] >> y['S'] >> z` is `x['R'](y)['S'](z)`. Shovel `<<`
writes: `Person << {'name': 'Alice'}` adds a node, and `Person << x['R'](y)` adds an R edge
between every x and y that match.
"""

from __future__ import annotations

import copy
from collections.abc import Iterator
from dataclasses import dataclass, replace
from functools import reduce
from typing import TYPE_CHECKING, NoReturn

from ..air.logex import Logex
from ..air.nom import Nom
from .expr import (ALIAS_HINT, Aggregate, AllOf, AnyOf, Condition, Distinct, Exists, Expr,
                   Membership, Negation, OrderKey, PropertyRef, Variable, compare, require_condition)
from .graph import Graph
from .helpers import empty, is_in, unique

if TYPE_CHECKING:
    from .project import Row

_DIRECTIONS = ["out", "in", "any"]

# How each direction is drawn in a pattern's repr, as in Cypher: (a)-[R]->(b)
_ARROWS = {"out": ("-", "->"), "in": ("<-", "-"), "any": ("-", "-")}


class Label:
    """A node label such as `User`, optionally bound to a graph so patterns built from it can run.

        User()                    a fresh node variable
        User[{'name': 'Alice'}]   a fresh variable with property filters
        User['R':](y)             a hop from a fresh variable
        User << {'name': 'Al'}    shovel: add a node with this label (the label must be bound to a graph)
        User << x['R'](y)         shovel: add an R edge for every match of x and y

    Comparing or iterating a label raises: a bare label is not a variable (see ALIAS_HINT).
    """

    __hash__ = object.__hash__

    def __init__(self, name: str, graph: Graph | None = None) -> None: self.name, self.graph = name, graph

    def __call__(self, name: str | None = None) -> NodeVar: return NodeVar(self, name)
    def __repr__(self) -> str:                              return self.name
    def __eq__(self, other: object) -> NoReturn:            raise TypeError(ALIAS_HINT)
    __ne__ = __eq__

    def __iter__(self) -> NoReturn:
        raise TypeError("a label cannot be iterated or unpacked; create variables one at a time")

    def __getitem__(self, item: object) -> NodeVar | PropertyRef | Pattern | PendingHop:
        match item:
            # A dict filters a fresh variable; a property name or a relationship starts from one
            case dict():                                         return NodeVar(self, filters=item)
            case str() | slice() | RelType() | NegatedRelType(): return NodeVar(self)[item]
            case list() if _is_rel_list(item):                   return NodeVar(self)[item]
            case _: raise TypeError(f"{ALIAS_HINT} Got {self.name}[{item!r}].")

    # Person << {'name': 'Alice'} adds a node; Person << x['KNOWS'](y) adds an edge per match
    def __lshift__(self, item: object) -> Label:
        """Shovel into the graph. Returns the label, so `Person <<= ...` keeps `Person` and shovels chain."""
        from .write import create_edges
        match (self.graph, item):
            case (None, _):                  raise ValueError(f"{self.name} is not bound to a graph; "
                                                              f"build it with graph.label({self.name!r})")
            case (Graph() as graph, dict()):    graph.create_node(self.name, item)
            case (Graph() as graph, Pattern()): create_edges(graph, item)
            case (_, PendingHop()):          item._incomplete()
            case (_, OptionalHop()):         item.hop._incomplete()
            case _:                          raise TypeError(f"shovel a dict of properties or a pattern "
                                                             f"into {self.name}, not {item!r}")
        return self


# _filters(x, {"city": "Paris"}) -> (x['city'] == 'Paris',), _filters(x, None) -> ()
def _filters(variable: Variable, filters: dict[str, object] | None) -> tuple[Condition, ...]:
    """The conditions of a dict filter such as `User[{'name': 'Alice'}]`."""
    match filters:
        case None: return ()
        case _:    return tuple(_filter(variable, key, value) for key, value in filters.items())


# _filter(x, "city", "Paris") -> x['city'] == 'Paris', _filter(x, "city", ["Paris", "Rome"]) -> one of them
def _filter(variable: Variable, key: object, expected: object) -> Condition:
    """One entry of a dict filter. Lists and tuples mean "one of", as in docs/history.py."""
    match (key, expected):
        # Not via set(), which would merge 1 and True
        case (str(), list() | tuple()): return Membership(PropertyRef(variable, key), tuple(expected), negated=False)
        case (str(), dict()):           raise TypeError("nested dict filters are not supported")
        case (str(), _):                return compare(PropertyRef(variable, key), "==", expected)
        case _:                         raise TypeError(f"filter keys are property names, got {key!r}")


class NodeVar(Variable):
    """A node variable, optionally labelled and filtered.

        x['name']        a property
        x['R':](y)       a hop (also x[:'R'], x['R'], x[r:] with r = Rel('R'))
        x(_)             DISTINCT x
        x(...)           the pattern of x alone, given more items

    Attributes are private, so that `x.name`, which the sketches use for a property, raises
    instead of returning something about the variable itself.
    """

    def __init__(self, label: Label | None = None, name: str | None = None,
                 filters: dict[str, object] | None = None) -> None:
        self._label, self._name = label, name
        self._graph: Graph | None = getattr(label, "graph", None)  # None for an unlabelled variable
        self._filters = _filters(self, filters)

    def __getitem__(self, item: object) -> PropertyRef | Pattern | PendingHop:
        match item:
            case str(): return PropertyRef(self, item)
            case _:     return Pattern.starting_at(self)[item]

    def __call__(self, *items: object) -> Distinct | Pattern | PendingHop | list[Row]:
        match items:
            case (Nom(),): return Distinct(self)
            case _:        return Pattern.starting_at(self)(*items)

    def __and__(self, other: object) -> NoReturn:
        raise TypeError("variables cannot be combined with &; write (x != a) & (x != b)")

    __or__ = __and__

    def __invert__(self) -> NoReturn: raise TypeError("negate a condition or a pattern, not a variable")

    def __repr__(self) -> str:
        match (self._name, self._label):
            case (None, None):    return "()"
            case (None, Label()): return f"{self._label.name}()"
            case _:               return str(self._name)


class RelType:
    """An edge type such as `KNOWS`, the edge counterpart of a label.

        x[KNOWS](y)              a hop over it
        KNOWS()                  a fresh edge variable
        KNOWS[{'since': 2024}]   a fresh edge variable with property filters
        A | B, 'A' | B           either type
        ~A                       in a hop, x[~A](y): no such edge

    Comparing or iterating an edge type raises.
    """

    __hash__ = object.__hash__

    def __init__(self, *types: str) -> None:
        if (empty(types) or any(not isinstance(t, str) or empty(t) for t in types)):
            raise TypeError("a relationship type is a non-empty string")
        self._types = tuple(dict.fromkeys(types))  # each type once, in order

    def __call__(self, name: str | None = None) -> Rel:  return Rel(self, name=name)
    def __invert__(self) -> NegatedRelType:              return NegatedRelType(self)
    def __repr__(self) -> str:                           return " | ".join(self._types)

    def __eq__(self, other: object) -> NoReturn:
        raise TypeError("compare an edge variable's properties, not an edge type: r = KNOWS(), then r['since']")

    __ne__ = __eq__

    def __iter__(self) -> NoReturn:
        raise TypeError("an edge type cannot be iterated; for several edges at once write x[[A, B]](y)")

    def __getitem__(self, filters: object) -> Rel:
        match filters:
            case dict(): return Rel(self, filters)
            case _:      raise TypeError(f"{self!r}[...] takes a dict of edge properties, got {filters!r}")

    # KNOWS | LIKES -> RelType('KNOWS', 'LIKES'), and the same with 'LIKES' as a string
    def __or__(self, other: object) -> RelType:
        match other:
            case str():     return RelType(*self._types, other)
            case RelType(): return RelType(*self._types, *other._types)
            case _:         return NotImplemented

    # 'KNOWS' | LIKES -> RelType('KNOWS', 'LIKES')
    def __ror__(self, other: object) -> RelType:
        match other:
            case str(): return RelType(other, *self._types)
            case _:     return NotImplemented


class NegatedRelType:
    """`~KNOWS` in a hop: `x[~KNOWS](y)` keeps x only when no such edge reaches a y. `~~KNOWS` is KNOWS."""
    def __init__(self, type: RelType) -> None: self.type = type
    def __invert__(self) -> RelType:          return self.type

    def __repr__(self) -> str:
        if (len(self.type._types) == 1): return f"~{self.type!r}"
        else:                            return f"~({self.type!r})"


class Rel(Variable):
    """An edge variable of one or more types: `(r := Rel('ORDERS'))` or `KNOWS()`, then `x[r:](y)`.

    `r['quantity']` reads a property. `_props` keeps the filters as given, so a shovel can create
    the edge with them.
    """

    def __init__(self, type: str | RelType, filters: dict[str, object] | None = None,
                 name: str | None = None) -> None:
        match type:
            case RelType():                self._types = type._types
            case str() if not empty(type): self._types = (type,)
            case _:                        raise TypeError("a relationship type is a non-empty string or an edge type")
        match filters:
            case None: self._props: dict[str, object] = {}
            case _:    self._props = dict(filters)
        self._name = name
        self._filters = _filters(self, self._props)

    # Rel(KNOWS | LIKES)._type -> "KNOWS|LIKES", as Cypher writes it
    @property
    def _type(self) -> str: return "|".join(self._types)

    def __repr__(self) -> str:
        match self._name:
            case None: return f"Rel({self._type!r})"
            case _:    return self._name

    def __getitem__(self, item: object) -> PropertyRef:
        match item:
            case str(): return PropertyRef(self, item)
            case _:     raise TypeError("an edge variable only supports property access: r['name']")


# _is_rel_list([KNOWS, 'LIKES', {'RATED': {'stars': 5}}]) -> True, _is_rel_list([]) -> False
def _is_rel_list(item: object) -> bool:
    """`x[[A, B]](y)`: several edges between the same two nodes."""
    match item:
        case list() if not empty(item): return all(_is_rel_item(entry) for entry in item)
        case _:                         return False


# _is_rel_item(KNOWS) -> True, _is_rel_item({'RATED': {'stars': 5}}) -> True, _is_rel_item(5) -> False
def _is_rel_item(item: object) -> bool:
    """One entry of a relationship list: a type, an edge variable, or {type: properties}."""
    match item:
        case str() | Rel() | RelType(): return True
        case dict() if not empty(item): return all(isinstance(k, str) and isinstance(v, dict) for k, v in item.items())
        case _:                         return False


# _rels('KNOWS') -> (Rel('KNOWS'),), _rels([A, {'RATED': {'stars': 5}}]) -> (Rel(A), Rel('RATED', {...}))
def _rels(spec: object) -> tuple[Rel, ...]:
    """The edge variables one hop position stands for."""
    match spec:
        case Rel():                        return (spec,)
        case str() | RelType():            return (Rel(spec),)
        case dict():                       return tuple(Rel(type, props) for type, props in spec.items())
        case list() if _is_rel_list(spec): return tuple(rel for inner in spec for rel in _rels(inner))
        case _:                            raise TypeError(f"cannot use {spec!r} as a relationship")


# _is_hop_end('R') -> True, _is_hop_end(~KNOWS) -> True, _is_hop_end(5) -> False
def _is_hop_end(end: object) -> bool:
    """Whether a slice end names a relationship rather than a skip or limit."""
    match end:
        case str() | Rel() | RelType() | NegatedRelType(): return True
        case _:                                            return _is_rel_list(end)


# _hop_spec(slice('R', None)) -> ('R', "out"), _hop_spec(slice(None, 'R')) -> ('R', "in")
# _hop_spec(slice(0, 5)) -> None
def _hop_spec(item: slice) -> tuple[object, str] | None:
    """`'R':` is outgoing and `:'R'` incoming. Returns None for a skip/limit slice."""
    match (_is_hop_end(item.start), _is_hop_end(item.stop)):
        case (False, False):                                            return None
        case (True, False) if (item.stop is None and item.step is None):  return item.start, "out"
        case (False, True) if (item.start is None and item.step is None): return item.stop, "in"
        case _: raise TypeError("a hop is x['R':](y) or x[:'R'](y); a slice cannot name two relationships")


@dataclass(frozen=True, eq=False, repr=False)
class Hop:
    """One relationship step between two node variables."""
    source: NodeVar
    rel: Rel
    target: NodeVar
    direction: str

    # (alice)-[KNOWS]->(bob)
    def __repr__(self) -> str:
        left, right = _ARROWS[self.direction]
        return f"({self.source!r}){left}[{self.rel._type}]{right}({self.target!r})"


# _target(None) -> NodeVar(), _target(User) -> User(), _target(y) -> y
def _target(target: object) -> NodeVar:
    """A hop target as a node variable: empty means a new one, a label a new labelled one."""
    match target:
        case None:      return NodeVar()
        case Label():   return NodeVar(target)
        case NodeVar(): return target
        case _:         raise TypeError(f"a hop target is a label, a node variable or empty, got {target!r}")


class PendingHop:
    """`x['R':]` waiting for its target: `x['R'](y)`, or with ply, `x['R'] >> y`.

    `x[[A, B]]` waits with two edges, and `x[~A]` with a negated one, which ends the chain.
    Anything else raises, since a hop without a target is incomplete.
    """

    __hash__ = object.__hash__

    def __init__(self, source: Pattern, rel: object, direction: str) -> None:
        assert direction in _DIRECTIONS
        if (source.tail is None):
            raise TypeError("a hop cannot continue after a negated hop x[~R](y); "
                            "start a new pattern and join it with &")
        self.source, self.direction = source, direction
        self.rels: tuple[Rel, ...]
        match rel:
            case NegatedRelType(): self.negated, self.rels = True, (Rel(rel.type),)
            case _:                self.negated, self.rels = False, _rels(rel)

    # The first edge variable, which names the hop in messages
    @property
    def rel(self) -> Rel: return self.rels[0]

    def __pos__(self) -> OptionalHop: return OptionalHop(self)

    # x['R'](y) -> the pattern with the hop; x[~R](y) -> x where no R edge reaches a y, ending the chain
    def __call__(self, target: object = None) -> Pattern:
        target = _target(target)
        tail = self.source.tail
        assert tail is not None  # checked when the hop was created
        hops = [Hop(tail, rel, target, self.direction) for rel in self.rels]
        if (self.negated): return replace(self.source.where(~Pattern.starting_at(tail)._add_hop(hops[0])), tail=None)
        else:              return reduce(Pattern._add_hop, hops, self.source)

    # Ply: x['R'] >> y is x['R'](y), and x['R'] >> y['S'] >> z is x['R'](y)['S'](z)
    def __rshift__(self, other: object) -> Pattern | PendingHop:
        """Complete the hop with the node the right side starts with, then join the rest."""
        match other:
            case Label() | NodeVar():             return self(other)
            case PendingHop():                    return other._continuing(self(other.source.nodes[0]) & other.source)
            case Pattern() if empty(other.nodes): raise TypeError("the right side of >> must start with a node")
            case Pattern():                       return self(other.nodes[0]) & other
            case OptionalHop() | OptionalMatch():
                raise TypeError("an optional part cannot follow >>; put + in front of the whole chain")
            case _:
                raise TypeError(f"the right side of >> must start with a node, like y or y['R'], not {other!r}")

    # The same pending hop, continuing from `source` instead (ply joins the stems first)
    def _continuing(self, source: Pattern) -> PendingHop:
        result = copy.copy(self)
        result.source = source
        return result

    def _incomplete(self, *args: object) -> NoReturn:
        name = self.rel._type
        raise TypeError(f"the hop {name!r} needs a target: x[{name!r}](y) or x[{name!r}] >> y. "
                        "To read a property, index a variable rather than a pattern.")

    __getitem__ = __iter__ = __bool__ = __eq__ = __ne__ = _incomplete


# hop_from(x, 'KNOWS', "any", y) -> x['KNOWS'](y)
def hop_from(variable: Variable, type: str, direction: str, target: object) -> Pattern:
    """`x['R'](y)` reached through a property reference: a hop from a node variable."""
    match variable:
        case NodeVar(): return PendingHop(Pattern.starting_at(variable), type, direction)(target)
        case _:         raise TypeError("only a node variable can start a hop")


class OptionalHop:
    """`(+x)['R':]` waiting for its target; calling it gives an optional match."""
    def __init__(self, hop: PendingHop) -> None:              self.hop = hop
    def __call__(self, target: object = None) -> OptionalMatch: return +self.hop(target)
    def __rshift__(self, other: object) -> OptionalMatch | OptionalHop:  return +(self.hop >> other)


class OptionalMatch:
    """`+pattern`: keep the match even when this part finds nothing.

    Whatever follows joins the optional part, so `(+x)['R'](y)` is `+x['R'](y)`.
    """

    __iter__ = None  # otherwise __getitem__ would make it iterable

    def __init__(self, pattern: Pattern) -> None:                    self.pattern = pattern
    def __getitem__(self, item: object) -> OptionalMatch | OptionalHop: return +self.pattern[item]
    def __repr__(self) -> str:                                       return f"+{self.pattern!r}"

    def __call__(self, *items: object) -> OptionalMatch | OptionalHop:
        if empty(items): raise TypeError("an optional part cannot run on its own; put it in a query: x[+part]")
        else:            return +self.pattern[items]


# _same_graph(g, None, g) -> g, _same_graph(None) -> None, _same_graph(g, h) -> ValueError
def _same_graph(*graphs: Graph | None) -> Graph | None:
    """The one graph the labels are bound to, if any; mixing two graphs is an error."""
    match unique(graph for graph in graphs if graph is not None):
        case ():       return None
        case (graph,): return graph
        case _:        raise ValueError("a pattern cannot mix labels bound to different graphs")


# condition_variables(y['age'] > x['age'], visible) -> {x, y}
# condition_variables(~x['R'](z), visible) -> {x}: z only has to exist
def condition_variables(condition: Condition, visible: set[Variable]) -> set[Variable]:
    """The variables a condition needs from its surroundings.

    A sub-pattern inside `exists` needs only the variables it shares with `visible`; its other
    variables are existential.
    """
    match condition:
        case AllOf() | AnyOf(): return condition_variables(condition._left, visible) \
                                     | condition_variables(condition._right, visible)
        case Negation():        return condition_variables(condition._inner, visible)
        case Exists():          return _exists_variables(condition.pattern, visible)
        case _:                 return _read_variables(condition)


# _exists_variables(x['R'](z)[z['age'] > y['age']], {x, y}) -> {x, y}
def _exists_variables(sub: Pattern, visible: set[Variable]) -> set[Variable]:
    """The outer variables an exists sub-pattern uses, in its hops or in its own conditions."""
    inside = visible | set(sub.variables())
    needed = [set(sub.variables()), *(condition_variables(inner, inside) for inner in sub.conditions)]
    return set().union(*needed) & visible


# _read_variables(x['age'] > y['age']) -> {x, y}
def _read_variables(condition: Condition) -> set[Variable]:
    """The variables an atomic condition reads, from whichever of left, right and expr it has."""
    sides = [getattr(condition, attribute, None) for attribute in ["left", "right", "expr"]]
    return set().union(*(side.variables() for side in sides if isinstance(side, Expr)))


# split_conditions(x[+x['R'](y), y['age'] > 3, x['age'] > 3]) -> ([x['age'] > 3], [y['age'] > 3])
def split_conditions(pattern: Pattern) -> tuple[tuple[Condition, ...], tuple[Condition, ...]]:
    """`(early, late)`: late conditions mention an optional variable, so they run after the optional parts."""
    required = set(pattern.variables())
    everything = set(pattern.all_variables())
    def is_late(condition: Condition) -> bool: return not empty(condition_variables(condition, everything) - required)

    early = tuple(condition for condition in pattern.conditions if not is_late(condition))
    late  = tuple(condition for condition in pattern.conditions if is_late(condition))
    return early, late


# _exists_in(~x['R'](y) & (x['age'] > 3)) -> [x['R'](y)]
def _exists_in(condition: Condition) -> list[Pattern]:
    """The sub-patterns a condition tests for, not looking inside them."""
    match condition:
        case AllOf() | AnyOf(): return _exists_in(condition._left) + _exists_in(condition._right)
        case Negation():        return _exists_in(condition._inner)
        case Exists():          return [condition.pattern]
        case _:                 return []


# p = x[r:](y); _check_edge_scopes(p[+p]) -> ValueError: `r` would be bound twice
def _check_edge_scopes(pattern: Pattern, outer: tuple[Rel, ...] = ()) -> None:
    """An edge variable is bound in one scope only, even when a hop object is reused.

    Binding it again in an optional part or an exists sub-pattern (as in `p[+p]`) has no clear meaning.
    """
    scopes = [pattern, *pattern.optionals]
    bound = (*outer, *(hop.rel for part in scopes for hop in part.hops))
    if len(unique(bound)) != len(bound):
        raise ValueError("an edge variable can appear in only one hop, counting hops inside optional and "
                         "exists parts; to repeat a pattern, build it again")

    subs = [sub for part in scopes for condition in part.conditions for sub in _exists_in(condition)]
    for sub in subs: _check_edge_scopes(sub, bound)


# contains_aggregate(count(x)) -> True, contains_aggregate(x['age'] + 1) -> False
def contains_aggregate(expr: object) -> bool:
    """Whether an expression is an aggregate such as count().

    Never nested: Arithmetic refuses aggregates when it is built, and only properties and
    variables can be made distinct.
    """
    return isinstance(expr, Aggregate)


# _is_projection({'name': x['name']}) -> True, _is_projection({}) -> False
def _is_projection(item: dict[object, object]) -> bool:
    """Whether a dict in brackets names result columns: string keys to expressions."""
    return not empty(item) and all(isinstance(key, str) and isinstance(value, Expr) for key, value in item.items())


# _as_order_key(x['age']) -> +x['age'], _as_order_key(-x['age']) -> -x['age']
def _as_order_key(key: Expr | OrderKey) -> OrderKey:
    """A bare expression sorts ascending."""
    match key:
        case OrderKey(): return key
        case _:          return OrderKey(key, descending=False)


# _is_count(5) -> True, _is_count(-1) -> False, _is_count(True) -> False
def _is_count(bound: object) -> bool:
    """Whether a skip or limit is a non-negative int (bool excluded)."""
    return type(bound) is int and bound >= 0


@dataclass(frozen=True, eq=False)
class Pattern:
    """An immutable query. Every operation returns a new pattern.

        p[...] or p(...)     add conditions, optional parts (+q), order keys (+e/-e), a selection, a slice
        p['R':](y)           continue with a hop from the last node (also x[A | B], x[~A], x[[A, B]])
        p & q, p & cond      join patterns (sharing variables), or add a condition
        ~p, p.exists()       "has no match" and "has a match", as conditions
        +p                   an optional part, for another pattern's brackets
        p(), list(p), run()  run it, against `run(graph)` or the graph its labels are bound to

    The same as methods: where(*conditions) (all must hold), optional(q) (Cypher's OPTIONAL
    MATCH), select(*items) (expressions, or a dict of named ones), order_by(*keys) (a bare
    expression sorts ascending), distinct() (drop duplicate rows), simple() (distinct node
    variables bind distinct nodes), validate() (reject unclear patterns before they run).
    """

    nodes: tuple[NodeVar, ...] = ()
    hops: tuple[Hop, ...] = ()
    conditions: tuple[Condition, ...] = ()
    tail: NodeVar | None = None
    optionals: tuple[Pattern, ...] = ()
    selection: tuple[tuple[str | None, Expr], ...] | None = None  # (name or None, expression) pairs
    order: tuple[OrderKey, ...] = ()
    skip: int = 0
    limit: int | None = None
    is_distinct: bool = False
    is_simple: bool = False
    graph: Graph | None = None

    # A pattern of one node, with that node's filters as its conditions
    @staticmethod
    def starting_at(variable: NodeVar) -> Pattern:
        return Pattern(nodes=(variable,), conditions=variable._filters, tail=variable, graph=variable._graph)

    # Node variables then edge variables of the required part, in order of appearance
    def variables(self) -> tuple[Variable, ...]:
        return unique([*self.nodes, *(hop.rel for hop in self.hops)])

    # The variables of the required part, then those of each optional part
    def all_variables(self) -> tuple[Variable, ...]:
        return unique([*self.variables(), *(v for part in self.optionals for v in part.variables())])

    def __invert__(self) -> Negation:     return Negation(Exists(self))
    def __pos__(self) -> OptionalMatch:   return OptionalMatch(self)
    def __iter__(self) -> Iterator[Row]:  return iter(self.run())
    def __repr__(self) -> str:            return f"Pattern({', '.join(self._drawn())})"

    def __bool__(self) -> NoReturn:
        raise TypeError("a pattern has no truth value; run it, or use pattern.exists()")

    def __or__(self, other: object) -> NoReturn:
        raise TypeError("a union of patterns is not supported yet; | combines conditions")

    def __rshift__(self, other: object) -> NoReturn:
        raise TypeError("the left side of >> is a stem that ends in an edge, like x['R'] >> y")

    # --- building -------------------------------------------------------------------------

    @property
    def columns(self) -> list[tuple[str | None, Expr]]:
        """The selected (name, expression) pairs; empty when nothing is selected."""
        match self.selection:
            case None: return []
            case _:    return list(self.selection)

    @property
    def is_projected(self) -> bool:
        """Whether a selection, order, skip or limit has been added (after which no hops may be)."""
        return (self.selection is not None
             or not empty(self.order)
             or self.skip != 0
             or self.limit is not None)

    def require_plain(self, purpose: str) -> None:
        """Raise unless the pattern has only hops and conditions; `purpose` names the use."""
        if (not empty(self.optionals) or self.is_projected):
            raise TypeError(f"a pattern {purpose} can only have hops and conditions")

    def _require_unprojected(self) -> None:
        if (self.is_projected): raise TypeError("add hops and join patterns before selecting, ordering or limiting")

    # x['R'](y)._add_hop(y-[S]->z) -> x['R'](y)['S'](z); a new target node brings its filters along
    def _add_hop(self, hop: Hop) -> Pattern:
        self._require_unprojected()
        if is_in(hop.rel, [existing.rel for existing in self.hops]):
            raise ValueError("an edge variable can appear in only one hop")

        if is_in(hop.target, self.nodes): added = [*hop.rel._filters]
        else:                             added = [*hop.target._filters, *hop.rel._filters]

        return replace(self, nodes=unique([*self.nodes, hop.target]), hops=(*self.hops, hop),
                       conditions=(*self.conditions, *added), tail=hop.target,
                       graph=_same_graph(self.graph, hop.target._graph))

    def where(self, *conditions: object) -> Pattern:
        return replace(self, conditions=(*self.conditions, *(require_condition(c) for c in conditions)))

    def optional(self, pattern: Pattern) -> Pattern:
        pattern.require_plain("made optional")
        return replace(self, optionals=(*self.optionals, pattern), graph=_same_graph(self.graph, pattern.graph))

    # Selections are all positional, (None, expr), or all named, (name, expr)
    def _select(self, items: tuple[tuple[str | None, Expr], ...]) -> Pattern:
        old = self.columns
        if (not empty(old) and (old[0][0] is None) != (items[0][0] is None)):
            raise TypeError("select either named columns (a dict) or positional ones, not both")
        return replace(self, selection=(*old, *items))

    def select(self, *items: object) -> Pattern:
        if any(not isinstance((bad := item), (dict, Expr)) for item in items):
            raise TypeError(f"cannot select {bad!r}")
        return reduce(Pattern._apply, items, self)

    def order_by(self, *keys: Expr | OrderKey) -> Pattern:
        return replace(self, order=(*self.order, *(_as_order_key(key) for key in keys)))

    def distinct(self) -> Pattern:  return replace(self, is_distinct=True)
    def simple(self) -> Pattern:    return replace(self, is_simple=True)
    def exists(self) -> Exists:     return Exists(self)

    # p[2:5] -> skip 2, limit 3; only once per pattern
    def _slice(self, item: slice) -> Pattern:
        start, stop = item.start or 0, item.stop
        if (self.skip != 0 or self.limit is not None):
            raise TypeError("this pattern is already limited")
        if any(not _is_count(bad := bound) for bound in [start, stop] if bound is not None):
            raise TypeError(f"limit and skip are non-negative integers, got {bad!r}")
        if (item.step is not None):
            raise TypeError("a step is not supported in a query slice")

        if (stop is None): limit = None
        else:              limit = max(stop - start, 0)
        return replace(self, skip=start, limit=limit)

    # p._apply(x['age'] > 3) -> p.where(...); p._apply({'n': x['name']}) -> p.select(...)
    def _apply(self, item: object) -> Pattern:
        """Add one bracket item: a condition, optional part, order key, selection, list or slice."""
        match item:
            case Condition():     return self.where(item)
            case OptionalMatch(): return self.optional(item.pattern)
            case OrderKey():      return replace(self, order=(*self.order, item))
            case dict() if _is_projection(item):     return self._select(tuple(item.items()))
            case dict():          raise TypeError("a projection dict maps column names to expressions")
            case Expr():          return self._select(((None, item),))
            case list():          return reduce(Pattern._apply, item, self)
            case slice() if _hop_spec(item) is None: return self._slice(item)

            # Mistakes that are easy to make, with a hint for each
            case Label():   raise TypeError(ALIAS_HINT)
            case Pattern(): raise TypeError("inside [...] write +pattern for optional or ~pattern for 'not exists'; "
                                            "join patterns with &")
            case bool():    raise TypeError("got a plain True/False instead of a condition. Put the variable on "
                                            "the left (x['a'] == o, not o == x['a']).")
            case Logex():   raise TypeError(f"{item!r} has no subject; write e.g. x['age'] == (_ > 5)")
            case _:         raise TypeError(f"cannot use {item!r} in a query")

    def __getitem__(self, item: object) -> Pattern | PendingHop:
        """Start a hop, or add the items in the brackets (conditions, optional parts, selection)."""
        match item:
            # An edge variable the pattern has not bound yet starts a hop; a bound one is selected
            case str() | RelType() | NegatedRelType():             return PendingHop(self, item, "any")
            case list() if _is_rel_list(item):                     return PendingHop(self, item, "any")
            case Rel() if not is_in(item, self.all_variables()):   return PendingHop(self, item, "any")
            case slice() if (hop := _hop_spec(item)) is not None:  return PendingHop(self, *hop)
            case tuple():                                          return reduce(Pattern._apply, item, self)
            case _:                                                return self._apply(item)

    # --- combining ------------------------------------------------------------------------

    def __and__(self, other: object) -> Pattern:
        """Join two patterns, or add a condition. Joined patterns share their variables."""
        match other:
            case Condition(): return self.where(other)
            case Pattern():   return self._join(other)
            case _:           return NotImplemented

    def __rand__(self, other: object) -> Pattern:
        match other:
            case Condition(): return self.where(other)
            case _:           return NotImplemented

    def _join(self, other: Pattern) -> Pattern:
        self._require_unprojected()
        other._require_unprojected()
        if any(is_in(hop.rel, [o.rel for o in other.hops]) for hop in self.hops):
            raise ValueError("an edge variable can appear in only one hop")
        return replace(
            self,
            nodes=unique([*self.nodes, *other.nodes]),
            hops=(*self.hops, *other.hops),
            conditions=unique([*self.conditions, *other.conditions]),
            tail=other.tail,
            optionals=(*self.optionals, *other.optionals),
            is_distinct=(self.is_distinct or other.is_distinct),
            is_simple=(self.is_simple or other.is_simple),
            graph=_same_graph(self.graph, other.graph),
        )

    # --- checking and running -------------------------------------------------------------

    def validate(self) -> None:
        """Reject patterns whose meaning would be unclear, before they run.

        Checks that each edge variable is bound once, that every variable a condition, selection
        or order key uses is bound, and that DISTINCT and aggregates order only by selected expressions.
        """
        _check_edge_scopes(self)
        visible = self._check_conditions()
        self._check_projection(visible)

    # Each optional part sees the required variables and those of the optional parts before it
    def _check_conditions(self) -> set[Variable]:
        """Check that each condition uses only variables bound by the time it runs; return them all."""
        required = set(self.variables())
        visible = set(required)
        for part in self.optionals:
            part.require_plain("made optional")
            own = visible | set(part.variables())
            for condition in part.conditions: _check_condition(condition, own, own - (visible - required))
            visible = own
        for condition in self.conditions: _check_condition(condition, visible, required)
        return visible

    def _check_projection(self, visible: set[Variable]) -> None:
        """Check the selection and order keys: bound variables, unique names, and DISTINCT/aggregate rules."""
        items = [expr for _, expr in self.columns]
        ordered = [key.expr for key in self.order]

        for expr in [*items, *ordered]: _check_bound(expr.variables(), visible, expr)

        names = [name for name, _ in self.columns if name is not None]
        if (len(names) != len(set(names))):
            raise ValueError("column names must be unique")

        aggregated   = any(contains_aggregate(expr) for expr in [*items, *ordered])
        deduplicated = (self.is_distinct or any(isinstance(expr, Distinct) for expr in items))
        if (aggregated and self.selection is None):
            raise ValueError("ordering by an aggregate needs a selection")
        if (self.selection is None or not (aggregated or deduplicated)):
            return

        # With DISTINCT or aggregates, only selected values (or aggregates) can be sorted on
        selected = {expr.key() for expr in items}
        if any((bad := key).expr.key() not in selected and not (aggregated and contains_aggregate(key.expr))
               for key in self.order):
            raise ValueError(f"{bad!r}: with DISTINCT or aggregates, order by a selected expression")

    def run(self, graph: Graph | None = None) -> list[Row]:
        """Match against `graph`, or against the graph its labels are bound to."""
        from .match import run
        match (graph, self.graph):
            case (Graph(), _):    return run(graph, self)
            case (None, Graph()): return run(self.graph, self)
            case _:               raise ValueError("no graph: pass run(graph), or build labels with graph.label(name)")

    def __call__(self, *items: object) -> Pattern | PendingHop | list[Row]:
        """`pattern()` runs it; `pattern(...)` adds items, like `pattern[...]`."""
        if empty(items): return self.run()
        else:            return self[items]

    # Pattern((alice)-[KNOWS]->(bob)), or Pattern((alice)) when there are no hops
    def _drawn(self) -> list[str]:
        if empty(self.hops): return [f"({node!r})" for node in self.nodes]
        else:                return [repr(hop) for hop in self.hops]


# _check_bound({x, z}, {x, y}, cond) -> ValueError naming z
def _check_bound(needed: set[Variable], visible: set[Variable], where: object) -> None:
    """Raise if `where` uses a variable that the pattern does not bind."""
    unbound = needed - visible
    if empty(unbound): return
    names = ", ".join(sorted(repr(v) for v in unbound))
    raise ValueError(f"{where!r} uses {names}, which the pattern does not bind. "
                     "If you wrote a bare label, create a variable with Label() and reuse it.")


# _check_condition(~x['R'](y), visible={x, y}, safe_for_exists={x}) -> ValueError: y may be null
def _check_condition(condition: Condition, visible: set[Variable], safe_for_exists: set[Variable]) -> None:
    """Check that a condition only uses visible variables.

    `safe_for_exists` holds the variables that are certainly bound when the condition runs; an
    exists sub-pattern may not depend on any other (optional) variable.
    """
    match condition:
        case AllOf() | AnyOf():
            _check_condition(condition._left, visible, safe_for_exists)
            _check_condition(condition._right, visible, safe_for_exists)

        case Negation():
            _check_condition(condition._inner, visible, safe_for_exists)

        case Exists():
            sub = condition.pattern
            if not empty(condition_variables(condition, visible) - safe_for_exists):
                raise ValueError("an exists / ~pattern condition cannot use variables from an optional part")
            for inner in sub.conditions:
                _check_condition(inner, visible | set(sub.variables()), safe_for_exists | set(sub.variables()))

        case _:
            _check_bound(condition_variables(condition, visible), visible, condition)
