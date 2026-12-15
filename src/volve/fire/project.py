"""Turning matches into rows: selection, grouping, DISTINCT, ordering and limits.

Matches are first put in a canonical order (by element id), which makes results, collected lists
and limits deterministic.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterator, Mapping, Sequence
from typing import TypeAlias, cast

from . import values
from .expr import Aggregate, Bindings, Distinct, Expr, Variable
from .graph import Edge, Node
from .helpers import empty
from .pattern import Pattern, contains_aggregate


class Match(Mapping[Variable, Node | Edge | None]):
    """One result of a query without a selection: `match[variable]` is a Node, Edge or None."""
    def __init__(self, bindings: dict[Variable, Node | Edge | None]) -> None: self._bindings = bindings

    def __getitem__(self, variable: Variable) -> Node | Edge | None: return self._bindings[variable]
    def __iter__(self) -> Iterator[Variable]:                        return iter(self._bindings)
    def __len__(self) -> int:                                        return len(self._bindings)

    # Match(alice: 'a', R: 'e1', bob: 'b')
    def __repr__(self) -> str:
        inner = ", ".join(f"{v!r}: {getattr(e, 'id', None)!r}" for v, e in self._bindings.items())
        return f"Match({inner})"


Row: TypeAlias = Match | tuple[object, ...] | dict[str, object]
"""One query result: a Match without a selection, else a tuple or a dict of the selected values."""

# A row being built, with the values of its order keys: (row, [key values])
Entry: TypeAlias = tuple[Match | list[object], list[object]]


# _canonical(alice) -> (1, "a"), _canonical(None) -> (0,)
def _canonical(element: object) -> tuple[object, ...]:
    """A sort key that puts matches in a fixed order: unbound first, then by element id."""
    match element:
        case Node(): return (1, element.id)
        case Edge(): return (1, element.source, element.type, element.target, element.id)
        case _:      return (0,)


# aggregate(count(x), group) -> 3, aggregate(collect(x['name']), group) -> ["Alice", "Bob", "Carol"]
def aggregate(expr: Aggregate, group: Sequence[Bindings]) -> object:
    """Compute an aggregate over the matches of one group.

    Nulls are skipped. total and avg need numbers; least and greatest need values of one kind.
    """
    if (expr.argument is None): return len(group)  # count(): every match
    argument = expr.argument

    found = [value for env in group if (value := argument.evaluate(env)) is not None]
    if (expr.distinct): found = list({values.distinct_key(v): v for v in found}.values())

    match expr.function:
        case "count":   return len(found)
        case "collect": return found
        case "sum":     return _total(expr, found)
        case "avg":     return _mean(expr, found)
        case "min":     return _extreme(expr, found, min)
        case "max":     return _extreme(expr, found, max)
        case _:         raise ValueError(f"unknown aggregate {expr.function!r}")


# _total(total(x), [1, 2.5]) -> 3.5 (fsum when any value is a float), _total(total(x), []) -> 0
def _total(expr: Aggregate, found: list[object]) -> object:
    """Sum of numbers, exact for ints and Decimals."""
    if any(values.kind(v) != "number" for v in found):
        raise TypeError(f"{expr.spelling}() needs numbers, got {found!r}")
    numbers = cast(list[float], found)  # ints and Decimals too, checked above
    if any(isinstance(v, float) for v in numbers): return math.fsum(numbers)
    else:                                          return sum(numbers)


# _mean(avg(x), [1, 2]) -> 1.5, _mean(avg(x), []) -> None
def _mean(expr: Aggregate, found: list[object]) -> object:
    """Mean of numbers, as a float."""
    total = _total(expr, found)  # also checks that every value is a number
    if empty(found): return None
    else:            return float(cast(float, total)) / len(found)


# _extreme(least(x), [3, 1], min) -> 1, _extreme(least(x), [1, "a"], min) -> TypeError
def _extreme(expr: Aggregate, found: list[object], pick: Callable[..., object]) -> object:
    """The smallest or largest value, all of one kind."""
    mixed = (len({values.kind(v) for v in found}) > 1)
    if empty(found): return None
    if (mixed):      raise TypeError(f"{expr.spelling}() needs values of one kind, got {found!r}")
    else:            return pick(found, key=values.sort_key)


# _group_value(count(x), group) -> 3, _group_value(x['city'], group) -> "Paris" (the same for the whole group)
def _group_value(expr: Expr, group: Sequence[Bindings]) -> object:
    """A selected value for one group: an aggregate over it, or a grouping value from its first match."""
    match expr:
        case Aggregate():                          return aggregate(expr, group)
        case Distinct(inner=Aggregate() as inner): return aggregate(inner, group)
        case _:                                    return expr.evaluate(group[0])


# One evaluator per row: _value_in(env)(x['age']) -> 30, _value_over(group)(count(x)) -> 3
def _value_in(env: Bindings) -> Callable[[Expr], object]:              return lambda expr: expr.evaluate(env)
def _value_over(group: list[Bindings]) -> Callable[[Expr], object]:    return lambda expr: _group_value(expr, group)


# _groups(envs, [x['city']]) -> [[envs in Paris], [envs in Rome]]
def _groups(envs: Sequence[Bindings], keys: list[Expr]) -> list[list[Bindings]]:
    """Group matches by the values of `keys`, as Cypher groups by every non-aggregate it selects."""
    groups: dict[tuple[object, ...], list[Bindings]] = {}
    for env in envs: groups.setdefault(tuple(values.distinct_key(key.evaluate(env)) for key in keys), []).append(env)

    # With nothing to group by and no matches, aggregates still give one row: count() is 0
    if (empty(groups) and empty(keys)): return [[]]
    else:                               return list(groups.values())


# _entry([x['name']], [x['age']], positions, value) -> (["Alice"], [30])
def _entry(exprs: list[Expr], order: list[Expr], positions: dict[tuple[object, ...], int],
           value: Callable[[Expr], object]) -> Entry:
    """One row and its order-key values. An order key that is also selected reuses the selected value."""
    row = [value(expr) for expr in exprs]
    def key_value(expr: Expr) -> object:
        if (expr.key() in positions): return row[positions[expr.key()]]
        else:                         return value(expr)
    return (row, [key_value(expr) for expr in order])


# _deduplicated([(["a"], [1]), (["a"], [2])]) -> [(["a"], [1])]
def _deduplicated(entries: list[Entry]) -> list[Entry]:
    """Keep the first entry of each distinct row."""
    seen: dict[tuple[object, ...], Entry] = {}
    for row, keys in entries:
        seen.setdefault(tuple(values.distinct_key(v) for v in cast(list[object], row)), (row, keys))
    return list(seen.values())


def _selected_entries(pattern: Pattern, envs: Sequence[Bindings]) -> list[Entry]:
    """Rows of the selected values: one per match, or one per group when anything is aggregated."""
    exprs = [expr for _, expr in pattern.columns]
    order = [key.expr for key in pattern.order]
    # The first position of each selected expression, by key (reversed, so the first one wins)
    positions = {expr.key(): i for i, expr in reversed(list(enumerate(exprs)))}

    if any(contains_aggregate(expr) for expr in [*exprs, *order]):
        keys = [expr for expr in exprs if not contains_aggregate(expr)]
        evaluators = [_value_over(group) for group in _groups(envs, keys)]
    else:
        evaluators = [_value_in(env) for env in envs]
    entries = [_entry(exprs, order, positions, value) for value in evaluators]

    if (pattern.is_distinct or any(isinstance(expr, Distinct) for expr in exprs)): return _deduplicated(entries)
    else:                                                                          return entries


# project(x[{'name': x['name']}, -x['age'], :2], envs) -> [{'name': 'Carol'}, {'name': 'Alice'}]
def project(pattern: Pattern, envs: Sequence[Bindings]) -> list[Row]:
    """Turn matches into rows: select, group, deduplicate, order, then skip and limit."""
    variables = pattern.all_variables()
    envs = sorted(envs, key=lambda env: tuple(_canonical(env.get(v)) for v in variables))
    order = [key.expr for key in pattern.order]

    if (pattern.selection is None):
        matches = [Match({v: env.get(v) for v in variables}) for env in envs]
        entries: list[Entry] = [(match, [e.evaluate(env) for e in order]) for match, env in zip(matches, envs)]
    else:
        entries = _selected_entries(pattern, envs)

    # Stable sorts applied from the last key to the first
    for index in reversed(range(len(pattern.order))):
        entries.sort(key=lambda entry: values.sort_key(entry[1][index]), reverse=pattern.order[index].descending)

    if (pattern.limit is None): end = None
    else:                       end = pattern.skip + pattern.limit
    rows = [row for row, _ in entries[pattern.skip:end]]

    # The shape of each row: a Match, a tuple of positional columns, or a dict of named ones
    if (pattern.selection is None): return cast(list[Row], rows)
    names = [name for name, _ in pattern.columns]
    if (names[0] is None):          return [tuple(cast(list[object], row)) for row in rows]
    else:                           return [dict(zip(cast(list[str], names), cast(list[object], row))) for row in rows]
