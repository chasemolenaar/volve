"""The pattern language: labels, variables, hops, and immutable query patterns.

::

    (a := User())['KNOWS':](b := User())[b['age'] > 30, {'name': b['name']}]

``x['R':](y)`` follows an edge out of x, ``x[:'R'](y)`` follows one into x, and
``x['R'](y)`` ignores direction. An edge variable ``r = Rel('R')`` can stand in for
the string in all three.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, NoReturn, TypeVar

from ..air.logex import Logex
from ..air.nom import Nom
from .expr import (ALIAS_HINT, Aggregate, AllOf, AnyOf, Arithmetic, Condition, Distinct, Exists, Expr,
                   Membership, Negation, OrderKey, PropertyRef, Variable, compare, require_condition)
from .graph import Graph

if TYPE_CHECKING:
    from .project import Row

_T = TypeVar("_T")

_DIRECTIONS = ("out", "in", "any")


class Label:
    """A node label such as ``User``. Call it to get a fresh variable."""

    def __init__(self, name: str, graph: Graph | None = None) -> None:
        self.name, self.graph = name, graph

    def __call__(self, name: str | None = None) -> NodeVar:
        return NodeVar(self, name)

    def __getitem__(self, item: object) -> NodeVar | PropertyRef | Pattern | PendingHop:
        """``User[{'name': 'Alice'}]`` is a filtered variable; ``User['R':]`` starts a hop."""
        if isinstance(item, dict):
            return NodeVar(self, filters=item)
        if isinstance(item, (str, slice)):
            return NodeVar(self)[item]
        raise TypeError(f"{ALIAS_HINT} Got {self.name}[{item!r}].")

    def __eq__(self, other: object) -> NoReturn:
        raise TypeError(ALIAS_HINT)

    def __ne__(self, other: object) -> NoReturn:
        raise TypeError(ALIAS_HINT)

    __hash__ = object.__hash__

    def __iter__(self) -> NoReturn:
        raise TypeError("a label cannot be iterated or unpacked; create variables one at a time")

    def __repr__(self) -> str:
        return self.name


def _filter(variable: Variable, key: object, expected: object) -> Condition:
    """One entry of a dict filter. Lists and tuples mean "one of", as in docs/history.py."""
    if not isinstance(key, str):
        raise TypeError(f"filter keys are property names, got {key!r}")
    if isinstance(expected, (list, tuple)):
        # Not via set(), which would merge 1 and True.
        return Membership(PropertyRef(variable, key), tuple(expected), negated=False)
    if isinstance(expected, dict):
        raise TypeError("nested dict filters are not supported")
    return compare(PropertyRef(variable, key), "==", expected)


class NodeVar(Variable):
    """A node variable. Indexing reads a property or starts a hop."""

    # Attributes are private so that `x.name`, which the sketches use for a property,
    # raises instead of returning something about the variable itself.
    def __init__(self, label: Label | None = None, name: str | None = None,
                 filters: dict[str, object] | None = None) -> None:
        self._label, self._name = label, name
        self._graph = None if label is None else label.graph
        self._filters = tuple(_filter(self, k, v) for k, v in (filters or {}).items())

    def __getitem__(self, item: object) -> PropertyRef | Pattern | PendingHop:
        if isinstance(item, str):
            return PropertyRef(self, item)
        return Pattern.starting_at(self)[item]

    def __call__(self, *items: object) -> Distinct | Pattern | PendingHop | list[Row]:
        if len(items) == 1 and isinstance(items[0], Nom):
            return Distinct(self)
        return Pattern.starting_at(self)(*items)

    def __and__(self, other: object) -> NoReturn:
        raise TypeError("variables cannot be combined with &; write (x != a) & (x != b)")

    __or__ = __and__

    def __invert__(self) -> NoReturn:
        raise TypeError("negate a condition or a pattern, not a variable")

    def __repr__(self) -> str:
        return self._name or (f"{self._label.name}()" if self._label else "()")


class Rel(Variable):
    """An edge variable: ``(r := Rel('ORDERS'))`` then ``x[r:](y)`` and ``r['quantity']``."""

    def __init__(self, type: str, filters: dict[str, object] | None = None, name: str | None = None) -> None:
        if not isinstance(type, str) or not type:
            raise TypeError("a relationship type is a non-empty string")
        self._type, self._name = type, name
        self._filters = tuple(_filter(self, k, v) for k, v in (filters or {}).items())

    def __getitem__(self, item: object) -> PropertyRef:
        if isinstance(item, str):
            return PropertyRef(self, item)
        raise TypeError("an edge variable only supports property access: r['name']")

    def __repr__(self) -> str:
        return self._name or f"Rel({self._type!r})"


def _hop_spec(item: slice) -> tuple[str | Rel, str] | None:
    """``'R':`` is outgoing and ``:'R'`` incoming. Returns None for a limit/skip slice."""
    ends = (item.start, item.stop)
    if not any(isinstance(end, (str, Rel)) for end in ends):
        return None
    if item.step is not None or (item.start is not None and item.stop is not None):
        raise TypeError("a hop is x['R':](y) or x[:'R'](y); a slice cannot name two relationships")
    if item.start is not None:
        return item.start, "out"
    return item.stop, "in"


@dataclass(frozen=True, eq=False)
class Hop:
    """One relationship step between two node variables."""
    source: NodeVar
    rel: Rel
    target: NodeVar
    direction: str


class PendingHop:
    """``x['R':]`` waiting for its target."""

    def __init__(self, source: Pattern, rel: str | Rel, direction: str) -> None:
        assert direction in _DIRECTIONS
        self.source = source
        self.rel = rel if isinstance(rel, Rel) else Rel(rel)
        self.direction = direction

    def __call__(self, target: object = None) -> Pattern:
        if target is None:
            target = NodeVar()
        elif isinstance(target, Label):
            target = NodeVar(target)
        if not isinstance(target, NodeVar):
            raise TypeError(f"a hop target is a label, a node variable or empty, got {target!r}")
        assert self.source.tail is not None  # every pattern built so far ends at a node
        return self.source._add_hop(Hop(self.source.tail, self.rel, target, self.direction))

    def __pos__(self) -> OptionalHop:
        return OptionalHop(self)

    def _incomplete(self, *args: object) -> NoReturn:
        raise TypeError(f"the hop {self.rel._type!r} needs a target: x[{self.rel._type!r}](y). "
                        "To read a property, index a variable rather than a pattern.")

    __getitem__ = __iter__ = __bool__ = __eq__ = __ne__ = _incomplete
    __hash__ = object.__hash__


def hop_from(variable: Variable, type: str, direction: str, target: object) -> Pattern:
    """``x['R'](y)`` called on a property reference: a hop from a node variable."""
    if not isinstance(variable, NodeVar):
        raise TypeError("only a node variable can start a hop")
    return PendingHop(Pattern.starting_at(variable), type, direction)(target)


class OptionalHop:
    """``(+x)['R':]`` waiting for its target."""

    def __init__(self, hop: PendingHop) -> None:
        self.hop = hop

    def __call__(self, target: object = None) -> OptionalMatch:
        return +self.hop(target)


class OptionalMatch:
    """``+pattern``: keep the match even when this part finds nothing.

    Whatever follows joins the optional part, so ``(+x)['R'](y)`` is ``+x['R'](y)``.
    """

    def __init__(self, pattern: Pattern) -> None:
        self.pattern = pattern

    def __getitem__(self, item: object) -> OptionalMatch | OptionalHop:
        return +self.pattern[item]

    def __call__(self, *items: object) -> OptionalMatch | OptionalHop:
        if not items:
            raise TypeError("an optional part cannot run on its own; put it in a query: x[+part]")
        return +self.pattern[items]

    __iter__ = None  # Otherwise __getitem__ would make it iterable.

    def __repr__(self) -> str:
        return f"+{self.pattern!r}"


def _unique(items: Iterable[_T]) -> tuple[_T, ...]:
    """Deduplicate by object identity, keeping order. (`==` on variables builds conditions.)"""
    return tuple({id(item): item for item in items}.values())


def _same_graph(*graphs: Graph | None) -> Graph | None:
    """The one graph the labels are bound to, if any; mixing two graphs is an error."""
    found = _unique(g for g in graphs if g is not None)
    if len(found) > 1:
        raise ValueError("a pattern cannot mix labels bound to different graphs")
    return found[0] if found else None


def condition_variables(condition: Condition, visible: set[Variable]) -> set[Variable]:
    """The variables a condition needs from its surroundings.

    A sub-pattern inside ``exists`` needs the variables it shares with ``visible``;
    its other variables are existential.
    """
    if isinstance(condition, (AllOf, AnyOf)):
        return condition_variables(condition._left, visible) | condition_variables(condition._right, visible)
    if isinstance(condition, Negation):
        return condition_variables(condition._inner, visible)
    if isinstance(condition, Exists):
        sub = condition.pattern
        needed = set(sub.variables()) & visible
        for inner in sub.conditions:
            needed |= condition_variables(inner, visible | set(sub.variables())) & visible
        return needed
    found: set[Variable] = set()
    for attribute in ("left", "right", "expr"):
        side = getattr(condition, attribute, None)
        if isinstance(side, Expr):
            found |= side.variables()
    return found


def split_conditions(pattern: Pattern) -> tuple[tuple[Condition, ...], tuple[Condition, ...]]:
    """``(early, late)``: late conditions mention an optional variable, so run after them."""
    required = set(pattern.variables())
    everything = set(pattern.all_variables())
    early: list[Condition] = []
    late: list[Condition] = []
    for condition in pattern.conditions:
        (late if condition_variables(condition, everything) - required else early).append(condition)
    return tuple(early), tuple(late)


def _hops_in(part: Pattern | Condition) -> Iterator[Hop]:
    """Every hop of a pattern or condition, including optional and exists parts."""
    if isinstance(part, Pattern):
        yield from part.hops
        for optional in part.optionals:
            yield from _hops_in(optional)
        for condition in part.conditions:
            yield from _hops_in(condition)
    elif isinstance(part, (AllOf, AnyOf)):
        yield from _hops_in(part._left)
        yield from _hops_in(part._right)
    elif isinstance(part, Negation):
        yield from _hops_in(part._inner)
    elif isinstance(part, Exists):
        yield from _hops_in(part.pattern)


def _exists_in(condition: Condition) -> list[Pattern]:
    """The sub-patterns a condition tests for, not looking inside them."""
    if isinstance(condition, (AllOf, AnyOf)):
        return _exists_in(condition._left) + _exists_in(condition._right)
    if isinstance(condition, Negation):
        return _exists_in(condition._inner)
    return [condition.pattern] if isinstance(condition, Exists) else []


def _check_edge_scopes(pattern: Pattern, outer: tuple[Rel, ...] = ()) -> None:
    """An edge variable is bound in one scope only, even when a hop object is reused.

    Binding it again in an optional part or an exists sub-pattern (as in ``p[+p]``) has
    no clear meaning.
    """
    scopes = (pattern, *pattern.optionals)
    bound = (*outer, *(hop.rel for part in scopes for hop in part.hops))
    if len(_unique(bound)) != len(bound):
        raise ValueError("an edge variable can appear in only one hop, counting hops inside optional and "
                         "exists parts; to repeat a pattern, build it again")
    for part in scopes:
        for condition in part.conditions:
            for sub in _exists_in(condition):
                _check_edge_scopes(sub, bound)


def contains_aggregate(expr: object) -> bool:
    """Whether an expression is, or contains, an aggregate such as count()."""
    if isinstance(expr, Aggregate):
        return True
    if isinstance(expr, Distinct):
        return contains_aggregate(expr.inner)
    if isinstance(expr, Arithmetic):
        return contains_aggregate(expr.left) or contains_aggregate(expr.right)
    return False


@dataclass(frozen=True, eq=False)
class Pattern:
    """An immutable query. Every operation returns a new pattern."""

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

    @staticmethod
    def starting_at(variable: NodeVar) -> Pattern:
        """A pattern of one node, with that node's filters as its conditions."""
        return Pattern(nodes=(variable,), conditions=variable._filters, tail=variable, graph=variable._graph)

    def variables(self) -> tuple[Variable, ...]:
        """Node variables then edge variables of the required part, in order of appearance."""
        return _unique((*self.nodes, *(hop.rel for hop in self.hops)))

    def all_variables(self) -> tuple[Variable, ...]:
        """The variables of the required part, then those of each optional part."""
        return _unique((*self.variables(), *(v for part in self.optionals for v in part.variables())))

    # --- building -------------------------------------------------------------------------

    def require_plain(self, purpose: str) -> None:
        """Raise unless the pattern has only hops and conditions; purpose names the use."""
        if self.optionals or self.selection is not None or self.order or self.skip or self.limit is not None:
            raise TypeError(f"a pattern {purpose} can only have hops and conditions")

    def _require_unprojected(self) -> None:
        if self.selection is not None or self.order or self.skip or self.limit is not None:
            raise TypeError("add hops and join patterns before selecting, ordering or limiting")

    def _add_hop(self, hop: Hop) -> Pattern:
        self._require_unprojected()
        if any(existing.rel is hop.rel for existing in self.hops):
            raise ValueError("an edge variable can appear in only one hop")
        new_node = not any(node is hop.target for node in self.nodes)
        conditions = (*self.conditions, *(hop.target._filters if new_node else ()), *hop.rel._filters)
        return replace(self, nodes=_unique((*self.nodes, hop.target)), hops=(*self.hops, hop),
                       conditions=conditions, tail=hop.target, graph=_same_graph(self.graph, hop.target._graph))

    def where(self, *conditions: object) -> Pattern:
        """Add conditions, which must all hold."""
        return replace(self, conditions=(*self.conditions, *(require_condition(c) for c in conditions)))

    def optional(self, pattern: Pattern) -> Pattern:
        """Add an optional part, like Cypher's OPTIONAL MATCH."""
        pattern.require_plain("made optional")
        return replace(self, optionals=(*self.optionals, pattern), graph=_same_graph(self.graph, pattern.graph))

    def _select(self, items: tuple[tuple[str | None, Expr], ...]) -> Pattern:
        old = self.selection or ()
        if old and (old[0][0] is None) != (items[0][0] is None):
            raise TypeError("select either named columns (a dict) or positional ones, not both")
        return replace(self, selection=(*old, *items))

    def select(self, *items: object) -> Pattern:
        """Choose the result columns: expressions, or a dict of named expressions."""
        result = self
        for item in items:
            if not isinstance(item, (dict, Expr)):
                raise TypeError(f"cannot select {item!r}")
            result = result._apply(item)
        return result

    def order_by(self, *keys: Expr | OrderKey) -> Pattern:
        """Sort by these keys; a bare expression sorts ascending."""
        converted = tuple(k if isinstance(k, OrderKey) else OrderKey(k, descending=False) for k in keys)
        return replace(self, order=(*self.order, *converted))

    def distinct(self) -> Pattern:
        """Drop duplicate rows."""
        return replace(self, is_distinct=True)

    def simple(self) -> Pattern:
        """Require distinct node variables to bind distinct nodes (no revisiting)."""
        return replace(self, is_simple=True)

    def exists(self) -> Exists:
        """A condition that holds when this pattern has at least one match."""
        return Exists(self)

    def _slice(self, item: slice) -> Pattern:
        """``p[skip:skip + limit]``: skip and limit the results, once."""
        if self.skip or self.limit is not None:
            raise TypeError("this pattern is already limited")
        start, stop = item.start or 0, item.stop
        for bound in (start, stop):
            if bound is not None and (type(bound) is not int or bound < 0):
                raise TypeError(f"limit and skip are non-negative integers, got {bound!r}")
        if item.step is not None:
            raise TypeError("a step is not supported in a query slice")
        limit = None if stop is None else max(stop - start, 0)
        return replace(self, skip=start, limit=limit)

    def _apply(self, item: object) -> Pattern:
        """Add one bracket item: a condition, optional part, order key, selection, list or slice."""
        if isinstance(item, Condition):
            return self.where(item)
        if isinstance(item, OptionalMatch):
            return self.optional(item.pattern)
        if isinstance(item, OrderKey):
            return replace(self, order=(*self.order, item))
        if isinstance(item, dict):
            if not item or not all(isinstance(k, str) and isinstance(v, Expr) for k, v in item.items()):
                raise TypeError("a projection dict maps column names to expressions")
            return self._select(tuple(item.items()))
        if isinstance(item, Expr):
            return self._select(((None, item),))
        if isinstance(item, list):
            result = self
            for inner in item:
                result = result._apply(inner)
            return result
        if isinstance(item, slice) and _hop_spec(item) is None:
            return self._slice(item)
        if isinstance(item, Label):
            raise TypeError(ALIAS_HINT)
        if isinstance(item, Pattern):
            raise TypeError("inside [...] write +pattern for optional or ~pattern for 'not exists'; "
                            "join patterns with &")
        if isinstance(item, bool):
            raise TypeError("got a plain True/False instead of a condition. Put the variable on the left "
                            "(x['a'] == o, not o == x['a']).")
        if isinstance(item, Logex):
            raise TypeError(f"{item!r} has no subject; write e.g. x['age'] == (_ > 5)")
        raise TypeError(f"cannot use {item!r} in a query")

    def __getitem__(self, item: object) -> Pattern | PendingHop:
        """Start a hop, or add the items in the brackets (conditions, optional parts, selection)."""
        # An edge variable the pattern has not bound yet starts a hop; a bound one is selected.
        if isinstance(item, str) or (isinstance(item, Rel) and item not in set(self.all_variables())):
            return PendingHop(self, item, "any")
        if isinstance(item, slice):
            hop = _hop_spec(item)
            if hop is not None:
                return PendingHop(self, *hop)
        if isinstance(item, tuple):
            result = self
            for inner in item:
                result = result._apply(inner)
            return result
        return self._apply(item)

    # --- combining ------------------------------------------------------------------------

    def __and__(self, other: object) -> Pattern:
        """Join two patterns, or add a condition. Joined patterns share their variables."""
        if isinstance(other, Condition):
            return self.where(other)
        if not isinstance(other, Pattern):
            return NotImplemented
        self._require_unprojected()
        other._require_unprojected()
        shared = {id(h.rel) for h in self.hops} & {id(h.rel) for h in other.hops}
        if shared:
            raise ValueError("an edge variable can appear in only one hop")
        return replace(
            self,
            nodes=_unique((*self.nodes, *other.nodes)),
            hops=(*self.hops, *other.hops),
            conditions=_unique((*self.conditions, *other.conditions)),
            tail=other.tail,
            optionals=(*self.optionals, *other.optionals),
            is_distinct=self.is_distinct or other.is_distinct,
            is_simple=self.is_simple or other.is_simple,
            graph=_same_graph(self.graph, other.graph),
        )

    def __rand__(self, other: object) -> Pattern:
        if isinstance(other, Condition):
            return self.where(other)
        return NotImplemented

    def __or__(self, other: object) -> NoReturn:
        raise TypeError("a union of patterns is not supported yet; | combines conditions")

    def __invert__(self) -> Negation:
        return Negation(Exists(self))

    def __pos__(self) -> OptionalMatch:
        return OptionalMatch(self)

    def __bool__(self) -> NoReturn:
        raise TypeError("a pattern has no truth value; run it, or use pattern.exists()")

    # --- checking and running -------------------------------------------------------------

    def validate(self) -> None:
        """Reject patterns whose meaning would be unclear, before they run.

        Checks that each edge variable is bound once, that every variable a condition,
        selection or order key uses is bound, and that DISTINCT and aggregates order only
        by selected expressions.
        """
        hops = _unique(_hops_in(self))
        if len(_unique(hop.rel for hop in hops)) != len(hops):
            raise ValueError("an edge variable can appear in only one hop, "
                             "counting hops inside optional and exists parts")
        _check_edge_scopes(self)
        required = set(self.variables())
        visible = set(required)
        for part in self.optionals:
            part.require_plain("made optional")
            own = visible | set(part.variables())
            for condition in part.conditions:
                _check_condition(condition, own, own - (visible - required))
            visible = own
        for condition in self.conditions:
            _check_condition(condition, visible, required)

        items = [] if self.selection is None else [expr for _, expr in self.selection]
        for expr in (*items, *(key.expr for key in self.order)):
            _check_bound(expr.variables(), visible, expr)
            if isinstance(expr, Arithmetic) and contains_aggregate(expr):
                raise ValueError("arithmetic over aggregates is not supported yet")
        names = [name for name, _ in self.selection or () if name is not None]
        if len(names) != len(set(names)):
            raise ValueError("column names must be unique")
        aggregated = any(contains_aggregate(e) for e in (*items, *(key.expr for key in self.order)))
        deduplicated = self.is_distinct or any(isinstance(e, Distinct) for e in items)
        if aggregated and self.selection is None:
            raise ValueError("ordering by an aggregate needs a selection")
        if self.selection is not None and (aggregated or deduplicated):
            selected = {e.key() for e in items}
            for key in self.order:
                if key.expr.key() not in selected and not (aggregated and contains_aggregate(key.expr)):
                    raise ValueError(f"{key!r}: with DISTINCT or aggregates, order by a selected expression")

    def run(self, graph: Graph | None = None) -> list[Row]:
        """Match against ``graph``, or against the graph its labels are bound to."""
        graph = self.graph if graph is None else graph
        if graph is None:
            raise ValueError("no graph: pass run(graph), or build labels with graph.label(name)")
        from .match import run
        return run(graph, self)

    def __call__(self, *items: object) -> Pattern | PendingHop | list[Row]:
        """``pattern()`` runs it; ``pattern(...)`` adds items, like ``pattern[...]``."""
        return self[items] if items else self.run()

    def __iter__(self) -> Iterator[Row]:
        return iter(self.run())

    def __repr__(self) -> str:
        arrows = {"out": ("-", "->"), "in": ("<-", "-"), "any": ("-", "-")}
        parts = [f"({h.source!r}){arrows[h.direction][0]}[{h.rel._type}]{arrows[h.direction][1]}({h.target!r})"
                 for h in self.hops] or [f"({node!r})" for node in self.nodes]
        return f"Pattern({', '.join(parts)})"


def _check_bound(needed: set[Variable], visible: set[Variable], where: object) -> None:
    """Raise if where uses a variable that the pattern does not bind."""
    unbound = needed - visible
    if unbound:
        names = ", ".join(sorted(repr(v) for v in unbound))
        raise ValueError(f"{where!r} uses {names}, which the pattern does not bind. "
                         "If you wrote a bare label, create a variable with Label() and reuse it.")


def _check_condition(condition: Condition, visible: set[Variable], safe_for_exists: set[Variable]) -> None:
    """Check that a condition only uses visible variables.

    ``safe_for_exists`` holds the variables that are certainly bound when the condition
    runs; an exists sub-pattern may not depend on any other (optional) variable.
    """
    if isinstance(condition, (AllOf, AnyOf)):
        _check_condition(condition._left, visible, safe_for_exists)
        _check_condition(condition._right, visible, safe_for_exists)
    elif isinstance(condition, Negation):
        _check_condition(condition._inner, visible, safe_for_exists)
    elif isinstance(condition, Exists):
        sub = condition.pattern
        if condition_variables(condition, visible) - safe_for_exists:
            raise ValueError("an exists / ~pattern condition cannot use variables from an optional part")
        inner_visible = visible | set(sub.variables())
        for inner in sub.conditions:
            _check_condition(inner, inner_visible, safe_for_exists | set(sub.variables()))
    else:
        _check_bound(condition_variables(condition, visible), visible, condition)
