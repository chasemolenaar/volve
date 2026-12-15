"""Pseudo-Operators for Tree Unpacking

*+ Path Unpacking Operator (Explore)
*- Leaf Unpacking Operator (Extract)

data[[*+data]] === [*-data]

An empty dict or list is a leaf, like a scalar.
"""
#%%
class Tree:
    def __init__(self, data): self.data = data
    def __pos__(self):        return PlusTree(self.data)
    def __neg__(self):        return MinusTree(self.data)

class PlusTree(Tree):
    def __init__(self, data): super().__init__(data)
    def __iter__(self):       return iter(star_plus(self.data))

class MinusTree(Tree):
    def __init__(self, data): super().__init__(data)
    def __iter__(self):       return iter(star_minus(self.data))

def star_plus(data, prev=None):
    if prev is None: prev = []
    match data:
        case dict() | list() if len(data) == 0: return [tuple(prev)]  # an empty dict or list is a leaf
        case dict(): return [result for key,   value in data.items()    for result in star_plus(value, [*prev, key])]
        case list(): return [result for index, value in enumerate(data) for result in star_plus(value, [*prev, index])]
        case _:      return [tuple(prev)]

def star_minus(data):
    match data:
        case dict() | list() if len(data) == 0: return [data]  # an empty dict or list is a leaf
        case dict(): return [result for key,   value in data.items()    for result in star_minus(value)]
        case list(): return [result for index, value in enumerate(data) for result in star_minus(value)]
        case _:      return [data]

tree = Tree({"hello": [{"x": 10, "y": 11, "z": 12}, {"a": 2, "b": 3}], "goodbye": {"wahooo": [19, 11], "yipeee": [0, 1, 2]}})
print([*+tree])  # Returns all paths in the tree
print([*-tree])  # Returns all leaf values in the tree
