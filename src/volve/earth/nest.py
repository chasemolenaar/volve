#%%
# Create a lambda object called with underscore _
# Used for creating small anonymous functions
# And shortening pandas code in self-referential situations
# EXAMPLES
# df[df['sex'] == 'M' & df['age'] > 30] becomes
# df[_['sex'] == 'M' & _['age'] > 30]
# Let's imagine we have a JSON object resembling
# the ones in test/data/trees.py (examples are in examples/nest.py)
#%%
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
    # Defining __eq__ removes the default hash, and the examples use paths as dict keys
    __hash__ = object.__hash__

    def __init__(self, path, condition=None):
        self.path = path
        self.condition = condition
    def __eq__(self, other):
        # Return a new IndexPath with a condition
        return IndexPath(self.path, condition=lambda x: x == other)
    
    def __ne__(self, other):
        return IndexPath(self.path, condition=lambda x: x != other)
    
    def __lt__(self, other):
        return IndexPath(self.path, condition=lambda x: x < other)
    
    def __contains__(self, item):
        return IndexPath(self.path, condition=lambda x: item in x)
_ = Indexer()
_['event', 0, 'script', 'id']  # Returns an IndexPath Object
_['request', 'auth', 'basic', :, 'value']  # Supports Slices
#%%
class MultiDimensional:
    def __init__(self, data):
        self.data = data
    def __getitem__(self, indices):
        if not isinstance(indices, tuple):
            indices = (indices,)
        return self._recursive_getitem(self.data, indices)
    def _recursive_getitem(self, data, indices):
        if not indices:
            return data
        head, *tail = indices
        # Handle Slicing
        if isinstance(head, slice):
            # A dict is sliced over its values, in insertion order
            items = list(data.values()) if isinstance(data, dict) else data
            return [self._recursive_getitem(item, tuple(tail)) for item in items[head]]
        
        # Handle list of keys/indices (parallel indexing)
        elif isinstance(head, list):
            results = []
            for h in head:
                # Tuple Deep Indexing Path
                if isinstance(h, tuple):
                    try:
                        results.append(self._recursive_getitem(data, h + tuple(tail)))
                    except Exception:
                        results.append(None)
                        
                # Indexer Deep Indexing Path
                elif isinstance(h, IndexPath):
                    try:
                        sub_result = self._recursive_getitem(data, h.path)
                        results.append(self._recursive_getitem(sub_result, tuple(tail)))
                    except Exception:
                        results.append(None)
                # Regular Parallel Indexing Path
                else:
                    try:
                        if isinstance(data, dict) and h in data:
                            results.append(self._recursive_getitem(data[h], tuple(tail)))
                        elif isinstance(data, list) and isinstance(h, int) and h < len(data):
                            results.append(self._recursive_getitem(data[h], tuple(tail)))
                        else:
                            results.append(None)
                    except Exception:
                        results.append(None)
            return results
        
        elif isinstance(head, IndexPath):
            try:
                sub_result = self._recursive_getitem(data, head.path)
                return self._recursive_getitem(sub_result, tuple(tail))
            except Exception:
                return None
        # A nested tuple is part of the path, unless it is itself a key
        # X[('a', 'b'), 'c'] => X['a', 'b', 'c']
        elif isinstance(head, tuple) and not self._has_key(data, head):
            return self._recursive_getitem(data, (*head, *tail))

        # Handle single index
        else:
            try:
                if isinstance(data, dict):
                    return self._recursive_getitem(data.get(head, None), tuple(tail))
                elif isinstance(data, list):
                    return self._recursive_getitem(data[head], tuple(tail))
                else:
                    return None
            except Exception:
                return None
    @staticmethod
    def _has_key(data: object, key: object) -> bool:
        """Whether data is a dict with this key; False for an unhashable key."""
        try:
            return isinstance(data, dict) and key in data
        except TypeError:  # Unhashable, e.g. a path containing a list
            return False

    def _evaluate_index(self, data, head, tail):
        try:
            if isinstance(head, IndexPath):
                # Evaluate the path 1st
                sub_data = self._recursive_getitem(data, head.path)
                if head.condition:
                    if isinstance(sub_data, list):
                        if not any(head.condition(item) for item in sub_data):
                            return []  # Instead of None
                    elif not head.condition(sub_data):
                        return None
                return self._recursive_getitem(data, tuple(tail))
            elif isinstance(data, dict):
                return self._recursive_getitem(data.get(head, None), tuple(tail))
            elif isinstance(data, list):
                return self._recursive_getitem(data[head], tuple(tail))
            else:
                return None
        except Exception:
            return None
# Consider creating variable width repeated underscores (of _{3,} length)
# Which create try-except blocks or something like that
