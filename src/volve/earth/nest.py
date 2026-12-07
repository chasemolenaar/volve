"""Nested (tree/JSON) indexing: Indexer, IndexPath, MultiDimensional.

`MultiDimensional(data)` wraps nested lists and dicts so one index expression can
walk into them. This module's `_` (an Indexer) builds paths and filters that refer
to "the current element", which shortens self-referential code. With Pandas you
write `df[(df['sex'] == 'M') & (df['age'] > 30)]`; here you apply the filters one
after another: `J[:, _['sex'] == 'M', _['age'] > 30]`. (`&`, `|` and `~` between
path filters are planned but don't exist yet.)

This `_` is not the Nom `_` from volve.air: that one builds Logexes over plain
values. Importing it under another name (`from volve.earth.nest import _ as path`)
keeps the two apart.

Examples, for JSON like the data in test/data/trees.py (more in examples/nest.py):

    J = MultiDimensional(data)
    J['item', 0, 'name']                 # path; a missing key/index gives None (or `missing=`)
    J['item', 0, 'name', 0]              # strings are leaves: indexing into one is missing
    J['item', :, 'name']                 # slice fans out (on a dict: over its values)
    J['item', :, ['name', ('a', 'b')]]   # list = parallel picks
    J['item', _['score'] >= 50, 'name']  # filter: on a list keeps matching elements
    J['item', _['spent'] > _['budget']]  # a filter can compare two fields of one element
    J[('item', 0), 'name']               # a tuple inside the path is spliced in: J['item', 0, 'name']

A filter on a single value (a dict, say) keeps or drops that value. To filter
the values of a dict, slice it first: J[:, _['score'] >= 50].
"""

from __future__ import annotations

import operator
import reprlib
from collections.abc import Callable, Iterable
from typing import Any

from .._sequence import ATOMIC, is_mapping
from .._sequence import is_sequence as _fans_out

# TODO: Make _ be a universal lambda instance
# lambda x: x + 2 <=> _ + 2 <=> {_: _+2}


class Indexer:
    """Builds IndexPaths: `_['a', 0]` is the path ('a', 0). Use the module's `_`."""

    def __getitem__(self, path: object) -> IndexPath:
        # X[0] => X[(0,)]
        return IndexPath(path if isinstance(path, tuple) else (path,))


class IndexPath:
    """A path into nested data, optionally with a condition on the value found there.

    Comparisons build a filter: `_['age'] >= 18`. The other side can be another
    path, which is looked up in the same element: `_['spent'] > _['budget']`.
    Use `.contains(item)` for membership, because Python coerces the result of
    `in` to a bool. Paths extend by indexing: `_['a']['b']` is `_['a', 'b']`.
    """
    # Defining __eq__ removes the default hash, and the examples use paths as dict keys
    __hash__ = object.__hash__
    _plain = False  # set in __init__; the default covers paths pickled by older versions

    def __init__(
        self,
        path: tuple[Any, ...],
        op: Callable[[Any, Any], Any] | None = None,
        operand: object = None,
        desc: str | None = None,
    ) -> None:
        self.path = path
        self.op = op            # op(value, operand) -> bool, or None for a plain path
        self.operand = operand  # a value, or an IndexPath resolved against the same element
        self._plain = _plain_keys(path)  # only keys/indexes: looked up with the fast walk
        self._desc = desc

    @property
    def condition(self) -> Callable[[Any], Any] | None:
        """The filter as a one-argument function (None for a plain path).

        Only available when the other side is a value, not another path."""
        if self.op is None:
            return None
        if isinstance(self.operand, IndexPath):
            raise TypeError(f"{self!r} compares two paths; it needs an element to look both up in")
        op, operand = self.op, self.operand
        return lambda x: op(x, operand)

    def _where(self, op: Callable[[Any, Any], Any], other: object, symbol: str) -> IndexPath:
        if self.op is not None:
            raise TypeError(f"{self!r} already has a condition; combine filters by "
                            "applying them one after another, e.g. J[:, f1, f2]")
        if isinstance(other, IndexPath) and other.op is not None:
            raise TypeError(f"Cannot compare a path with the filter {other!r}")
        return IndexPath(self.path, op, other, f"{symbol} {other!r}")

    def __getitem__(self, more: object) -> IndexPath:
        if self.op is not None:
            raise TypeError(f"Cannot index into the filter {self!r}; index the path first")
        return IndexPath(self.path + (more if isinstance(more, tuple) else (more,)))

    def __eq__(self, other: object) -> IndexPath:  # type: ignore[override]
        return self._where(operator.eq, other, "==")

    def __ne__(self, other: object) -> IndexPath:  # type: ignore[override]
        return self._where(operator.ne, other, "!=")

    def __lt__(self, other: object) -> IndexPath:
        return self._where(operator.lt, other, "<")

    def __le__(self, other: object) -> IndexPath:
        return self._where(operator.le, other, "<=")

    def __gt__(self, other: object) -> IndexPath:
        return self._where(operator.gt, other, ">")

    def __ge__(self, other: object) -> IndexPath:
        return self._where(operator.ge, other, ">=")

    def contains(self, item: object) -> IndexPath:
        """A filter that keeps elements whose value at this path contains `item`."""
        return self._where(_contains, item, "contains")

    def __bool__(self) -> bool:
        raise TypeError(
            f"The truth value of {self!r} is ambiguous; use it inside "
            "MultiDimensional indexing, e.g. J[:, _['age'] >= 18]. "
            "For membership use _[...].contains(item), not `in`."
        )

    def __repr__(self) -> str:
        path = ", ".join(repr(p) for p in self.path)
        return f"_[{path}]" + (f" {self._desc}" if self._desc else "")


def _contains(container: Any, item: object) -> bool:
    """`item in container`, as a function a condition can store."""
    return item in container


def _plain_keys(keys: tuple[Any, ...]) -> bool:
    """True if every step is a plain str or int key, with no slices, picks, filters or tuples."""
    return all(type(k) is str or type(k) is int for k in keys)


def _walk_keys(data: Any, keys: tuple[Any, ...]) -> Any:
    """Follow a path of plain keys; _MISSING if any step isn't there.

    The fast path: what MultiDimensional._get does for plain keys, minus the
    dispatch on each step's type. Strings are leaves.
    """
    for key in keys:
        if isinstance(data, _LEAF_TYPES):
            return _MISSING
        try:
            data = data[key]
        except (KeyError, IndexError, TypeError):
            return _MISSING
    return data


_ = Indexer()

_SKIP = object()     # marks an element removed by a filter
_MISSING = object()  # marks a key/index that isn't there (distinct from a stored None)
_LEAF_TYPES = ATOMIC  # indexable, but treated as single values


class MissingError(LookupError):
    """Raised by MultiDimensional(..., strict=True) when a path leads nowhere."""


class MultiDimensional:
    """Index nested lists/dicts with paths, slices, parallel picks and filters.

    `missing` is what a missing key/index turns into in results (default None).
    Pass a sentinel to tell missing values apart from stored Nones. Filters
    never match a missing value, so `_['score'] != 50` skips rows with no score.

    With `strict=True`, mistakes raise instead of quietly giving empty results:
    a missing key or index (including one looked up by a filter) raises
    MissingError, a LookupError, and a filter comparison that can't run, such
    as `'a' < 5`, raises TypeError. Use it when every path should exist, for
    example to catch a misspelled key; leave it off for data with optional fields.
    """
    def __init__(self, data: object, missing: object = None, *, strict: bool = False) -> None:
        self.data = data
        self.missing = missing
        self.strict = strict

    def __getitem__(self, indices: object) -> Any:
        path = indices if isinstance(indices, tuple) else (indices,)
        try:
            return self._out(self._get(self.data, path))
        except MissingError as e:
            raise MissingError(f"J[{', '.join(map(_show, path))}]: {e}") from None

    def _out(self, result: object) -> Any:
        if result is _MISSING:
            if self.strict:
                raise MissingError("a key or index on this path doesn't exist (strict=True)")
            return self.missing
        return self.missing if result is _SKIP else result

    def _get(self, data: Any, indices: tuple[Any, ...]) -> Any:
        # Plain keys and spliced tuples are walked in a loop (no recursion), so deep
        # paths are fine. Slices, picks and filters recurse once per operator.
        i = 0
        while i < len(indices):
            if data is _MISSING or data is _SKIP:
                return data
            head = indices[i]
            i += 1
            # Only slices, picks and spliced tuples need the rest of the path. Copying it on
            # every step would make a path of n plain keys cost O(n**2).

            # Slice: fan out over list items (a mapping is sliced over its values, in order)
            if isinstance(head, slice):
                if is_mapping(data):
                    items = list(data.values())
                elif _fans_out(data):
                    items = list(data)  # by position, also for arrays and Series
                else:
                    return _MISSING
                return self._map(items[head], indices[i:])

            # List of keys/indices: parallel picks; a tuple is a deep path
            if isinstance(head, list):
                for h in head:
                    if isinstance(h, IndexPath) and h.op is not None:
                        raise TypeError(
                            f"The filter {h!r} can't be one of several parallel picks, because "
                            "picks keep their positions. Filter first, then pick: "
                            "J[:, _['b'] > 2, ['a', 'b']]")
                rest = indices[i:]
                return [self._out(self._get(data, (h if isinstance(h, tuple) else (h,)) + rest))
                        for h in head]

            if isinstance(head, IndexPath):
                # Plain IndexPath: deep index along its path
                if head.op is None:
                    data = self._get(data, head.path)
                    continue
                # Filter on a list: keep matching elements
                if _fans_out(data):
                    return self._map([x for x in data if self._matches(x, head)], indices[i:])
                # Filter on a single value: keep it or drop it
                if not self._matches(data, head):
                    return _SKIP
                continue

            # A tuple inside the path is part of the path, unless it is itself a key:
            # J[('a', 'b'), 'c'] is J['a', 'b', 'c']
            if isinstance(head, tuple) and not self._has_key(data, head):
                indices, i = head + indices[i:], 0
                continue

            # Single key or index
            data = self._lookup(data, head)
        return data

    @staticmethod
    def _has_key(data: object, key: object) -> bool:
        try:
            return is_mapping(data) and key in data
        except TypeError:  # unhashable, e.g. a tuple holding a slice or a list
            return False

    @staticmethod
    def _lookup(data: Any, key: object) -> Any:
        if isinstance(data, _LEAF_TYPES):
            return _MISSING
        try:
            return data[key]
        except (KeyError, IndexError, TypeError):
            return _MISSING

    def _map(self, items: Iterable[Any], rest: tuple[Any, ...]) -> list[Any]:
        if _plain_keys(rest):  # the common case, e.g. J[:, 'a', 'b']: no filter can _SKIP
            if self.strict:
                return [self._out(_walk_keys(item, rest)) for item in items]
            missing = self.missing
            return [missing if r is _MISSING else r for r in (_walk_keys(item, rest) for item in items)]
        results = (self._get(item, rest) for item in items)
        return [self._out(r) for r in results if r is not _SKIP]

    def _matches(self, data: Any, index_path: IndexPath) -> bool:
        op = index_path.op
        assert op is not None  # only filters are matched
        path = index_path.path
        value = _walk_keys(data, path) if index_path._plain else self._get(data, path)
        if value is _MISSING or value is _SKIP:
            if self.strict and value is _MISSING:
                raise MissingError(f"the filter {index_path!r} found no value in {_short(data)} (strict=True)")
            return False
        operand = index_path.operand
        if isinstance(operand, IndexPath):
            # Path against path: look the other side up in the same element
            operand = (_walk_keys(data, operand.path) if operand._plain
                       else self._get(data, operand.path))
            if operand is _MISSING or operand is _SKIP:
                if self.strict and operand is _MISSING:
                    raise MissingError(f"the filter {index_path!r} found no value for its right-hand path "
                                       f"in {_short(data)} (strict=True)")
                return False
        result = None
        try:
            result = op(value, operand)
            return bool(result)
        except (KeyError, IndexError, TypeError) as e:
            if self.strict:
                raise TypeError(f"the filter {index_path!r} couldn't compare {_short(value)} "
                                f"(strict=True): {e}") from e
            return False  # incomparable, e.g. 'a' < 5, or pandas' NA
        except ValueError:
            if not hasattr(result, "__len__"):
                raise
            raise TypeError(
                f"{index_path!r} compared a whole array ({value!r}), which has no single "
                "truth value. Use .contains(x) for membership, or filter its elements "
                "with a slice: J[..., 'field', :, _[()] > x]") from None

def _short(value: object) -> str:
    """A repr of value cut to a readable length, for error messages."""
    return reprlib.repr(value)


def _show(index: object) -> str:
    """How index is written inside J[...] in error messages: `:` for slice(None)."""
    if isinstance(index, slice):
        parts = ["" if p is None else repr(p) for p in (index.start, index.stop, index.step)]
        return ":".join(parts[:2] if index.step is None else parts)
    return repr(index)


# Consider creating variable width repeated underscores (of _{3,} length)
# Which create try-except blocks or something like that
