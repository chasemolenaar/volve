"""Nested (tree/JSON) indexing: Indexer, IndexPath, MultiDimensional.

Create a lambda object called with underscore _
Used for creating small anonymous functions
And shortening pandas code in self-referential situations
EXAMPLES
df[(df['sex'] == 'M') & (df['age'] > 30)] could become
df[(_['sex'] == 'M') & (_['age'] > 30)]   # planned: & / | / ~ on paths don't exist yet
Today, apply the filters one after another: J[:, _['sex'] == 'M', _['age'] > 30]
Let's imagine we have a JSON object resembling
the ones in test/data/trees.py (examples are in examples/nest.py)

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

import operator
from decimal import InvalidOperation

from .._sequence import ATOMIC, is_mapping
from .._sequence import is_sequence as _fans_out

# TODO: Make _ be a universal lambda instance
# lambda x: x + 2 <=> _ + 2 <=> {_: _+2}


class Indexer:
    # Turns indices into a tuple (if not already)
    # X[0] => X[(0,)]
    def __getitem__(self, path):
        if not isinstance(path, tuple):
            path = (path,)
        return IndexPath(path)


class IndexPath:
    """A path into nested data, optionally with a condition on the value found there.

    Comparisons build a filter: `_['age'] >= 18`. The other side can be another
    path, which is looked up in the same element: `_['spent'] > _['budget']`.
    Use `.contains(item)` for membership, because Python coerces the result of
    `in` to a bool. Paths extend by indexing: `_['a']['b']` is `_['a', 'b']`.
    """
    # Defining __eq__ removes the default hash, and the examples use paths as dict keys
    __hash__ = object.__hash__

    def __init__(self, path, op=None, operand=None, desc=None):
        self.path = path
        self.op = op            # op(value, operand) -> bool, or None for a plain path
        self.operand = operand  # a value, or an IndexPath resolved against the same element
        self._desc = desc

    @property
    def condition(self):
        """The filter as a one-argument function (None for a plain path).

        Only available when the other side is a value, not another path."""
        if self.op is None:
            return None
        if isinstance(self.operand, IndexPath):
            raise TypeError(f"{self!r} compares two paths; it needs an element to look both up in")
        op, operand = self.op, self.operand
        return lambda x: op(x, operand)

    def _where(self, op, other, symbol):
        if self.op is not None:
            raise TypeError(f"{self!r} already has a condition; combine filters by "
                            "applying them one after another, e.g. J[:, f1, f2]")
        if isinstance(other, IndexPath) and other.op is not None:
            raise TypeError(f"Cannot compare a path with the filter {other!r}")
        return IndexPath(self.path, op, other, f"{symbol} {other!r}")

    def __getitem__(self, more):
        if self.op is not None:
            raise TypeError(f"Cannot index into the filter {self!r}; index the path first")
        return IndexPath(self.path + (more if isinstance(more, tuple) else (more,)))

    def __eq__(self, other):  # type: ignore[override]
        return self._where(operator.eq, other, "==")

    def __ne__(self, other):  # type: ignore[override]
        return self._where(operator.ne, other, "!=")

    def __lt__(self, other):
        return self._where(operator.lt, other, "<")

    def __le__(self, other):
        return self._where(operator.le, other, "<=")

    def __gt__(self, other):
        return self._where(operator.gt, other, ">")

    def __ge__(self, other):
        return self._where(operator.ge, other, ">=")

    def contains(self, item):
        return self._where(_contains, item, "contains")

    def __bool__(self):
        raise TypeError(
            f"The truth value of {self!r} is ambiguous; use it inside "
            "MultiDimensional indexing, e.g. J[:, _['age'] >= 18]. "
            "For membership use _[...].contains(item), not `in`."
        )

    def __repr__(self):
        path = ", ".join(repr(p) for p in self.path)
        return f"_[{path}]" + (f" {self._desc}" if self._desc else "")


def _contains(container, item):
    return item in container


_ = Indexer()

_SKIP = object()     # marks an element removed by a filter
_MISSING = object()  # marks a key/index that isn't there (distinct from a stored None)
_LEAF_TYPES = ATOMIC  # indexable, but treated as single values


class MultiDimensional:
    """Index nested lists/dicts with paths, slices, parallel picks and filters.

    `missing` is what a missing key/index turns into in results (default None).
    Pass a sentinel to tell missing values apart from stored Nones. Filters
    never match a missing value, so `_['score'] != 50` skips rows with no score.
    """
    def __init__(self, data, missing=None):
        self.data = data
        self.missing = missing

    def __getitem__(self, indices):
        if not isinstance(indices, tuple):
            indices = (indices,)
        return self._out(self._get(self.data, indices))

    def _out(self, result):
        return self.missing if result is _MISSING or result is _SKIP else result

    def _get(self, data, indices):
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
    def _has_key(data, key):
        try:
            return is_mapping(data) and key in data
        except TypeError:  # unhashable, e.g. a tuple holding a slice or a list
            return False

    @staticmethod
    def _lookup(data, key):
        if isinstance(data, _LEAF_TYPES):
            return _MISSING
        try:
            return data[key]
        except (KeyError, IndexError, TypeError):
            return _MISSING

    def _map(self, items, rest):
        results = (self._get(item, rest) for item in items)
        return [self._out(r) for r in results if r is not _SKIP]

    def _matches(self, data, index_path):
        value = self._get(data, index_path.path)
        if value is _MISSING or value is _SKIP:
            return False
        operand = index_path.operand
        if isinstance(operand, IndexPath):
            # Path against path: look the other side up in the same element
            operand = self._get(data, operand.path)
            if operand is _MISSING or operand is _SKIP:
                return False
        result = None
        try:
            result = index_path.op(value, operand)
            return bool(result)
        except (KeyError, IndexError, TypeError, InvalidOperation):
            return False  # incomparable, e.g. 'a' < 5, pandas' NA or Decimal('NaN') < 1
        except ValueError:
            if not hasattr(result, "__len__"):
                raise
            raise TypeError(
                f"{index_path!r} compared a whole array ({value!r}), which has no single "
                "truth value. Use .contains(x) for membership, or filter its elements "
                "with a slice: J[..., 'field', :, _[()] > x]") from None

# Consider creating variable width repeated underscores (of _{3,} length)
# Which create try-except blocks or something like that
