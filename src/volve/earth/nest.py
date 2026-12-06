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
    J['item', 0, 'name']                 # path; a missing key/index gives None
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

_SKIP = object()  # marks an element removed by a filter
_LOOKUP_ERRORS = (KeyError, IndexError, TypeError)


class MultiDimensional:
    def __init__(self, data):
        self.data = data

    def __getitem__(self, indices):
        if not isinstance(indices, tuple):
            indices = (indices,)
        result = self._get(self.data, indices)
        return None if result is _SKIP else result

    def _get(self, data, indices):
        if not indices:
            return data
        head, tail = indices[0], indices[1:]

        # Slice: fan out over list items (a dict is sliced over its values, in insertion order)
        if isinstance(head, slice):
            items = list(data.values()) if isinstance(data, dict) else data
            try:
                items = items[head]
            except _LOOKUP_ERRORS:
                return None
            return self._map(items, tail)

        # List of keys/indices: parallel picks; a tuple is a deep path
        if isinstance(head, list):
            return [self._pick(data, h, tail) for h in head]

        if isinstance(head, IndexPath):
            # Plain IndexPath: deep index along its path
            if head.condition is None:
                sub = self._get(data, head.path)
                return None if sub is None or sub is _SKIP else self._get(sub, tail)
            # Filter on a list: keep matching elements
            if isinstance(data, list):
                return self._map([x for x in data if self._matches(x, head)], tail)
            # Filter on a single value: keep it or drop it
            return self._get(data, tail) if self._matches(data, head) else _SKIP

        # Single key or index; a missing one gives None
        try:
            sub = data[head]
        except _LOOKUP_ERRORS:
            return None
        return self._get(sub, tail)

    def _map(self, items, tail):
        results = (self._get(item, tail) for item in items)
        return [r for r in results if r is not _SKIP]

    def _pick(self, data, h, tail):
        path = h + tail if isinstance(h, tuple) else (h,) + tail
        result = self._get(data, path)
        return None if result is _SKIP else result

    def _matches(self, data, index_path):
        value = self._get(data, index_path.path)
        if value is _SKIP:
            return False
        try:
            return bool(index_path.condition(value))
        except _LOOKUP_ERRORS:
            return False

# Consider creating variable width repeated underscores (of _{3,} length)
# Which create try-except blocks or something like that
