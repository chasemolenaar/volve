"""Tree unpacking: every path or every leaf of nested data.

    tree = Tree(data)
    [*+tree]   # every path to a leaf, as tuples of keys
    [*-tree]   # every leaf, in the same order

So `MultiDimensional(data)[[*+tree]] == [*-tree]`.

Empty dicts, lists and tuples count as leaves, so no part of the tree is lost:
the paths and leaves are enough to rebuild it. Both walks use an explicit
stack instead of recursion, so very deep data works.
"""
#%%
from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from typing import Any


class Tree:
    """Wrap data to unpack it: `[*+Tree(d)]` gives every path, `[*-Tree(d)]` every leaf.

    The unary + and - pick which; a bare Tree can't be iterated.
    """
    def __init__(self, data: object) -> None: self.data = data
    def __pos__(self) -> PlusTree:            return PlusTree(self.data)
    def __neg__(self) -> MinusTree:           return MinusTree(self.data)
    def __iter__(self) -> Iterator[Any]:
        raise TypeError("Unpack a Tree with [*+tree] for paths or [*-tree] for leaves")

class PlusTree(Tree):
    """`+Tree(d)`: iterates over the paths to every leaf, as tuples."""
    def __init__(self, data: object) -> None: super().__init__(data)
    def __iter__(self) -> Iterator[tuple[Any, ...]]: return iter(star_plus(self.data))

class MinusTree(Tree):
    """`-Tree(d)`: iterates over every leaf, in the same order as the paths."""
    def __init__(self, data: object) -> None: super().__init__(data)
    def __iter__(self) -> Iterator[Any]: return iter(star_minus(self.data))

def _children(node: object) -> list[tuple[Any, Any]] | None:
    """(key, child) pairs of a non-empty mapping, list or tuple; None for a leaf.

    Tuples are walked like lists, as MultiDimensional indexes into them. Other
    sequences (numpy arrays, Series) are leaves here, like strings."""
    if isinstance(node, Mapping):
        return list(node.items()) if node else None
    if isinstance(node, (list, tuple)):
        return list(enumerate(node)) if node else None
    return None

_EXIT = object()  # marks leaving a container, so cycles can be detected

_TUPLE_DEPTH = 64  # below this depth, paths are linked lists instead of tuples

def _child_path(path: Any, key: object) -> Any:
    """The path one step down. Shallow paths are tuples, which are cheapest to
    extend; past _TUPLE_DEPTH a path is a [key, parent_path] list, so very deep
    data doesn't copy an ever longer tuple at each level (O(depth**2))."""
    if type(path) is tuple and len(path) < _TUPLE_DEPTH:
        return path + (key,)
    return [key, path]

def _path(path: Any) -> tuple[Any, ...]:
    """A path from _child_path as a plain tuple."""
    keys = []
    while type(path) is list:
        keys.append(path[0])
        path = path[1]
    base: tuple[Any, ...] = path
    return base + tuple(reversed(keys)) if keys else base

def _walk(data: object, prev: Iterable[Any] = ()) -> Iterator[tuple[tuple[Any, ...], Any]]:
    """Yield (path, leaf) in depth-first order without recursion.

    Raises ValueError on a cycle (a container inside itself) instead of looping
    forever. A container shared by two branches is fine and is walked twice."""
    stack: list[tuple[Any, Any]] = [(tuple(prev), data)]
    open_ids: set[int] = set()  # containers on the current path
    while stack:
        path, node = stack.pop()
        if path is _EXIT:
            open_ids.discard(node)
            continue
        children = _children(node)
        if children is None:
            yield _path(path), node
            continue
        if id(node) in open_ids:
            raise ValueError(f"The tree contains itself at path {_path(path)!r}, so it has infinitely many paths")
        open_ids.add(id(node))
        stack.append((_EXIT, id(node)))
        stack.extend((_child_path(path, key), child) for key, child in reversed(children))

def star_plus(data: object, prev: Iterable[Any] | None = None) -> list[tuple[Any, ...]]:
    """Every path from the root of `data` to a leaf, each prefixed by `prev`."""
    return [path for path, _leaf in _walk(data, prev or ())]

def star_minus(data: object) -> list[Any]:
    """Every leaf of `data`, in the order star_plus lists their paths."""
    return [leaf for _path, leaf in _walk(data)]

#%%
if __name__ == "__main__":
    tree = Tree({
        "hello": [{"x": 10, "y": 11, "z": 12}, {"a": 2, "b": 3}],
        "goodbye": {"wahooo": [19, 11], "yipeee": [0, 1, 2]},
    })
    print([*+tree])  # Returns all paths in the tree
    print([*-tree])  # Returns all leaf values in the tree
