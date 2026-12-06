"""Pseudo-Operators for Tree Unpacking

*+ Path Unpacking Operator (Explore)
*- Leaf Unpacking Operator (Extract)

data[[*+data]] === [*-data]

Empty dicts, lists and tuples count as leaves, so no part of the tree is lost:
the paths and leaves are enough to rebuild it. Both walks use an explicit
stack instead of recursion, so very deep data works.
"""
#%%
class Tree:
    def __init__(self, data): self.data = data
    def __pos__(self):        return PlusTree(self.data)
    def __neg__(self):        return MinusTree(self.data)
    def __iter__(self):
        raise TypeError("Unpack a Tree with [*+tree] for paths or [*-tree] for leaves")

class PlusTree(Tree):
    def __init__(self, data): super().__init__(data)
    def __iter__(self):       return iter(star_plus(self.data))

class MinusTree(Tree):
    def __init__(self, data): super().__init__(data)
    def __iter__(self):       return iter(star_minus(self.data))

def _children(node):
    """(key, child) pairs of a non-empty dict, list or tuple; None for a leaf.

    Tuples are walked like lists, as MultiDimensional indexes into them."""
    match node:
        case dict() if node: return list(node.items())
        case list() | tuple() if node: return list(enumerate(node))
        case _:              return None

def _walk(data, prev=()):
    """Yield (path, leaf) in depth-first order without recursion."""
    stack = [(tuple(prev), data)]
    while stack:
        path, node = stack.pop()
        children = _children(node)
        if children is None:
            yield path, node
        else:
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
