"""Turning matches into rows: selection, grouping, DISTINCT, ordering and limits.

Matches are first put in a canonical order (by element id), which makes results,
collected lists and limits deterministic.
"""

from __future__ import annotations

import math
from collections.abc import Mapping

from . import values
from .expr import Aggregate, Distinct
from .graph import Edge, Node
from .pattern import Pattern, contains_aggregate


class Match(Mapping):
    """One result of a query without a selection: ``match[variable]`` is a Node, Edge or None."""

    def __init__(self, bindings: dict) -> None:
        self._bindings = bindings

    def __getitem__(self, variable):
        return self._bindings[variable]

    def __iter__(self):
        return iter(self._bindings)

    def __len__(self) -> int:
        return len(self._bindings)

    def __repr__(self) -> str:
        inner = ", ".join(f"{v!r}: {getattr(e, 'id', None)!r}" for v, e in self._bindings.items())
        return f"Match({inner})"


def _canonical(element) -> tuple:
    if isinstance(element, Node):
        return (1, element.id)
    if isinstance(element, Edge):
        return (1, element.source, element.type, element.target, element.id)
    return (0,)


def aggregate(expr: Aggregate, group: list):
    if expr.argument is None:
        return len(group)
    found = [value for env in group if (value := expr.argument.evaluate(env)) is not None]
    if expr.distinct:
        found = list({values.distinct_key(v): v for v in found}.values())
    if expr.function == "count":
        return len(found)
    if expr.function == "collect":
        return found
    if expr.function in ("sum", "avg"):
        if any(values.kind(v) != "number" for v in found):
            raise TypeError(f"{expr.spelling}() needs numbers, got {found!r}")
        if not found:
            return 0 if expr.function == "sum" else None
        total = math.fsum(found) if any(isinstance(v, float) for v in found) else sum(found)
        return total if expr.function == "sum" else float(total) / len(found)
    if not found:
        return None
    if len({values.kind(v) for v in found}) > 1:
        raise TypeError(f"{expr.spelling}() needs values of one kind, got {found!r}")
    return (min if expr.function == "min" else max)(found, key=values.sort_key)


def project(pattern: Pattern, envs: list) -> list:
    variables = pattern.all_variables()
    envs = sorted(envs, key=lambda env: tuple(_canonical(env.get(v)) for v in variables))
    items = pattern.selection
    order_exprs = [key.expr for key in pattern.order]

    # Each entry is (row, values of the order keys).
    entries = []
    if items is None:
        for env in envs:
            row = Match({v: env.get(v) for v in variables})
            entries.append((row, [expr.evaluate(env) for expr in order_exprs]))
    else:
        exprs = [expr for _, expr in items]
        positions = {}
        for i, expr in enumerate(exprs):
            positions.setdefault(expr.key(), i)
        aggregated = any(contains_aggregate(e) for e in (*exprs, *order_exprs))
        if aggregated:
            # Like Cypher, group by every selected expression that is not an aggregate.
            groups: dict = {}
            plain = [e for e in exprs if not contains_aggregate(e)]
            for env in envs:
                groups.setdefault(tuple(values.distinct_key(e.evaluate(env)) for e in plain), []).append(env)
            if not groups and not plain:
                groups[()] = []

            def value(expr, group):
                if contains_aggregate(expr):
                    return aggregate(expr.inner if isinstance(expr, Distinct) else expr, group)
                return expr.evaluate(group[0])

            for group in groups.values():
                row = [value(e, group) for e in exprs]
                keys = [row[positions[e.key()]] if e.key() in positions else value(e, group) for e in order_exprs]
                entries.append((row, keys))
        else:
            for env in envs:
                row = [e.evaluate(env) for e in exprs]
                keys = [row[positions[e.key()]] if e.key() in positions else e.evaluate(env) for e in order_exprs]
                entries.append((row, keys))

        if pattern.is_distinct or any(isinstance(e, Distinct) for e in exprs):
            unique: dict = {}
            for row, keys in entries:
                unique.setdefault(tuple(values.distinct_key(v) for v in row), (row, keys))
            entries = list(unique.values())

    # Stable sorts applied from the last key to the first.
    for index in reversed(range(len(pattern.order))):
        entries.sort(key=lambda entry: values.sort_key(entry[1][index]), reverse=pattern.order[index].descending)
    end = None if pattern.limit is None else pattern.skip + pattern.limit
    rows = [row for row, _ in entries[pattern.skip:end]]

    if items is None:
        return rows
    names = [name for name, _ in items]
    if names[0] is None:
        return [tuple(row) for row in rows]
    return [dict(zip(names, row)) for row in rows]
