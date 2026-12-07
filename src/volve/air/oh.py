

"""`o`: the "any one item" wildcard.

`o == x` is True for any x except None. Inside an Agex it stands for one item:
`Agex([1, o, 3]) == [1, 2, 3]`. Its counterpart `...` stands for a run of items.
"""


from __future__ import annotations

from typing import NoReturn


class Oh:
    # Defining __eq__ removes the default hash
    __hash__ = object.__hash__

    def __init__(self):
        pass

    def __eq__(self, other: object) -> bool:
        return other is not None

    def __ne__(self, other):
        return other is None

    def __ne__(self, other):
        return other is None

    def __getitem__(self, items):
        # Planned in docs/oh_matching.py (o[...] building a volve object, X[o] indexing)
        raise NotImplementedError("o[...] is not implemented yet; use Agex([...]) for array patterns")

    def __iter__(self):
        raise TypeError("o cannot be unpacked; use ... inside an Agex to match a run of items")

    def __iter__(self) -> NoReturn:
        raise TypeError("o cannot be unpacked; use ... inside an Agex to match a run of items")

    def __repr__(self) -> str:
        return "o"

    # `o` is a singleton: copies and unpickled values are the same object
    def __reduce__(self):
        return "o"

    def __copy__(self):
        return self

    def __deepcopy__(self, memo):
        return self

# Initialize Oh class instance as `o`
o = Oh()
