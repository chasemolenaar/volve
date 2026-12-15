#%%
from operator import eq, ne, lt, le, gt, ge, contains

def predicate(op):
    return lambda self, other: IndexPath(self.path, lambda x: op(x, other))

class Indexer:
    def __getitem__(self, path): return IndexPath(path)

_ = Indexer()  # _['event', 0, 'script', 'id'] is an IndexPath

class IndexPath:
    def __init__(self, path, condition=None):
        self.path = path if isinstance(path, tuple) else (path,)
        self.condition = condition  # set by a comparison: (_['v'] < 5).condition(4) -> True

    __hash__     = object.__hash__
    __eq__       = predicate(eq)
    __ne__       = predicate(ne)
    __lt__       = predicate(lt)
    __le__       = predicate(le)
    __gt__       = predicate(gt)
    __ge__       = predicate(ge)
    __contains__ = predicate(contains)

# _is_key({('a', 'b'): 1}, ('a', 'b')) -> True, _is_key({'a': {}}, ('a', 'b')) -> False
def _is_key(data, key):
    """Whether `data` is a dict that has `key` itself as a key; a path with a list in it is never one."""
    try:              return isinstance(data, dict) and key in data
    except TypeError: return False

class MultiDimensional:
    def __init__(self, data): self.data = data
    def __getitem__(self, indices): return self._get(self.data, (indices,))

    def _get(self, data, indices):
        if not indices: return data
        head, *tail = indices
        match head:
            case set():
                if len(head) != 1: raise ValueError("Expected singleton set.")
                try: value = self._get(data, list(head))
                except (KeyError, IndexError, TypeError): return None
                return self._get(value, tail)
            case slice() if isinstance(data, dict): return [self._get(v, tail) for v in list(data.values())[head]]
            case slice():     return [self._get(v, tail) for v in data[head]]
            case list():      return [self._get(data, [h, *tail]) for h in head]
            # A nested tuple is part of the path, unless the dict has that very tuple as a key
            case tuple() if not _is_key(data, head): return self._get(data, [*head, *tail])
            case IndexPath(): return self._get(self._get(data, head.path), tail)
            case _:           return self._get(data[head], tail)

# data = MultiDimensional({
#     "hello": [
#         {"x": 10, "y": 11, "z": 12},
#         {"a": 2, "b": 3, "x": 19}
#     ],
#     "goodbye": {
#         "wah": [19, 11],
#         "yip": [5, 6, 7]
#     }
# })

# data["hello", [0,1], ['x']]  # Returns [10, None]