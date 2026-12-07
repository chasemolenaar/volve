"""Tree unpacking: every path or every leaf of nested data.

    tree = Tree(data)
    [*+tree]   # every path to a leaf, as tuples of keys
    [*-tree]   # every leaf, in the same order

data[[*+data]] === [*-data]

Empty dicts, lists and tuples count as leaves, so no part of the tree is lost:
the paths and leaves are enough to rebuild it. Both walks use an explicit
stack instead of recursion, so very deep data works.
"""
#%%
from collections.abc import Mapping



class Tree:
    def __init__(self, data): self.data = data
    def __pos__(self):        return PlusTree(self.data)
    def __neg__(self):        return MinusTree(self.data)
    def __iter__(self):
        raise TypeError("Unpack a Tree with [*+tree] for paths or [*-tree] for leaves")

class PlusTree(Tree):
    """`+Tree(d)`: iterates over the paths to every leaf, as tuples."""
    def __init__(self, data: object) -> None: super().__init__(data)
    def __iter__(self) -> Iterator[tuple[Any, ...]]: return iter(star_plus(self.data))

class MinusTree(Tree):
    """`-Tree(d)`: iterates over every leaf, in the same order as the paths."""
    def __init__(self, data: object) -> None: super().__init__(data)
    def __iter__(self) -> Iterator[Any]: return iter(star_minus(self.data))

def _children(node):
    """(key, child) pairs of a non-empty mapping, list or tuple; None for a leaf.

    Tuples are walked like lists, as MultiDimensional indexes into them. Other
    sequences (numpy arrays, Series) are leaves here, like strings."""
    if isinstance(node, Mapping):
        return list(node.items()) if node else None
    if isinstance(node, (list, tuple)):
        return list(enumerate(node)) if node else None
    return None

_EXIT = object()  # marks leaving a container, so cycles can be detected

def _walk(data, prev=()):
    """Yield (path, leaf) in depth-first order without recursion.

    Raises ValueError on a cycle (a container inside itself) instead of looping
    forever. A container shared by two branches is fine and is walked twice."""
    stack = [(tuple(prev), data)]
    open_ids = set()  # containers on the current path
    while stack:
        path, node = stack.pop()
        if path is _EXIT:
            open_ids.discard(node)
            continue
        children = _children(node)
        if children is None:
            yield path, node
            continue
        if id(node) in open_ids:
            raise ValueError(f"The tree contains itself at path {path!r}, so it has infinitely many paths")
        open_ids.add(id(node))
        stack.append((_EXIT, id(node)))
        stack.extend((path + (key,), child) for key, child in reversed(children))

def _children(node):
    """(key, child) pairs of a non-empty mapping, list or tuple; None for a leaf.

    Tuples are walked like lists, as MultiDimensional indexes into them. Other
    sequences (numpy arrays, Series) are leaves here, like strings."""
    if isinstance(node, Mapping):
        return list(node.items()) if node else None
    if isinstance(node, (list, tuple)):
        return list(enumerate(node)) if node else None
    return None

_EXIT = object()  # marks leaving a container, so cycles can be detected

def _walk(data, prev=()):
    """Yield (path, leaf) in depth-first order without recursion.

    Raises ValueError on a cycle (a container inside itself) instead of looping
    forever. A container shared by two branches is fine and is walked twice."""
    stack = [(tuple(prev), data)]
    open_ids = set()  # containers on the current path
    while stack:
        path, node = stack.pop()
        if path is _EXIT:
            open_ids.discard(node)
            continue
        children = _children(node)
        if children is None:
            yield path, node
            continue
        if id(node) in open_ids:
            raise ValueError(f"The tree contains itself at path {path!r}, so it has infinitely many paths")
        open_ids.add(id(node))
        stack.append((_EXIT, id(node)))
        stack.extend((path + (key,), child) for key, child in reversed(children))

def star_plus(data, prev=None):
    return [path for path, _leaf in _walk(data, prev or ())]

def star_minus(data):
    return [leaf for _path, leaf in _walk(data)]

#%%
if __name__ == "__main__":
    tree = Tree({"hello": [{"x": 10, "y": 11, "z": 12}, {"a": 2, "b": 3}], "goodbye": {"wahooo": [19, 11], "yipeee": [0, 1, 2]}})
    print([*+tree])  # Returns all paths in the tree
    print([*-tree])  # Returns all leaf values in the tree
