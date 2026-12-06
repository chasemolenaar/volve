"""Nested (tree/JSON) indexing: Indexer, IndexPath, MultiDimensional.

Create a lambda object called with underscore _
Used for creating small anonymous functions
And shortening pandas code in self-referential situations
EXAMPLES
df[df['sex'] == 'M' & df['age'] > 30] becomes
df[_['sex'] == 'M' & _['age'] > 30]
Let's imagine we have a JSON object resembling
the ones in test/data/trees.py (examples are in examples/nest.py)

    J = MultiDimensional(data)
    J['item', 0, 'name']                 # path; a missing key/index gives None (or `missing=`)
    J['item', 0, 'name', 0]              # strings are leaves: indexing into one is missing
    J['item', :, 'name']                 # slice fans out (on a dict: over its values)
    J['item', :, ['name', ('a', 'b')]]   # list = parallel picks
    J['item', _['score'] >= 50, 'name']  # filter: on a list keeps matching elements
"""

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

    Comparisons build a filter: `_['age'] >= 18`. Use `.contains(item)` for
    membership, because Python coerces the result of `in` to a bool.
    """
    # Defining __eq__ removes the default hash, and the examples use paths as dict keys
    __hash__ = object.__hash__

    def __init__(self, path, condition=None, desc=None):
        self.path = path
        self.condition = condition
        self._desc = desc

    def _where(self, condition, desc):
        return IndexPath(self.path, condition=condition, desc=desc)

    def __eq__(self, other):  # type: ignore[override]
        # Return a new IndexPath with a condition
        return self._where(lambda x: x == other, f"== {other!r}")

    def __ne__(self, other):  # type: ignore[override]
        return self._where(lambda x: x != other, f"!= {other!r}")

    def __lt__(self, other):
        return self._where(lambda x: x < other, f"< {other!r}")

    def __le__(self, other):
        return self._where(lambda x: x <= other, f"<= {other!r}")

    def __gt__(self, other):
        return self._where(lambda x: x > other, f"> {other!r}")

    def __ge__(self, other):
        return self._where(lambda x: x >= other, f">= {other!r}")

    def contains(self, item):
        return self._where(lambda x: item in x, f"contains {item!r}")

    def __bool__(self):
        raise TypeError(
            f"The truth value of {self!r} is ambiguous; use it inside "
            "MultiDimensional indexing, e.g. J[:, _['age'] >= 18]. "
            "For membership use _[...].contains(item), not `in`."
        )

    def __repr__(self):
        path = ", ".join(repr(p) for p in self.path)
        return f"_[{path}]" + (f" {self._desc}" if self._desc else "")



_ = Indexer()

_SKIP = object()     # marks an element removed by a filter
_MISSING = object()  # marks a key/index that isn't there (distinct from a stored None)
_LEAF_TYPES = (str, bytes, bytearray)  # indexable, but treated as single values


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
        # Plain keys are walked in a loop (no recursion), so deep paths are fine.
        # Slices, picks and filters recurse once per operator, not per level.
        for i, head in enumerate(indices):
            if data is _MISSING or data is _SKIP:
                return data
            rest = indices[i + 1:]

            # Slice: fan out over list items (a dict is sliced over its values, in insertion order)
            if isinstance(head, slice):
                if isinstance(data, dict):
                    items = list(data.values())
                elif isinstance(data, (list, tuple)):
                    items = data
                else:
                    return _MISSING
                return self._map(items[head], rest)

            # List of keys/indices: parallel picks; a tuple is a deep path
            if isinstance(head, list):
                return [self._out(self._get(data, (h if isinstance(h, tuple) else (h,)) + rest))
                        for h in head]

            if isinstance(head, IndexPath):
                # Plain IndexPath: deep index along its path
                if head.condition is None:
                    data = self._get(data, head.path)
                    continue
                # Filter on a list: keep matching elements
                if isinstance(data, (list, tuple)):
                    return self._map([x for x in data if self._matches(x, head)], rest)
                # Filter on a single value: keep it or drop it
                if not self._matches(data, head):
                    return _SKIP
                continue

            # A tuple inside the path is part of the path, unless it is itself a key:
            # J[('a', 'b'), 'c'] is J['a', 'b', 'c']
            if isinstance(head, tuple) and not self._has_key(data, head):
                return self._get(data, head + rest)

            # Single key or index
            data = self._lookup(data, head)
        return data

    @staticmethod
    def _has_key(data, key):
        try:
            return isinstance(data, dict) and key in data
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
        try:
            return bool(index_path.condition(value))
        except (KeyError, IndexError, TypeError):
            return False

# Consider creating variable width repeated underscores (of _{3,} length)
# Which create try-except blocks or something like that