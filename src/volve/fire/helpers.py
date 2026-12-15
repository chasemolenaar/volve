"""Small helpers that make common checks read the same way everywhere in FIRE."""

from collections.abc import Iterable, Sized
from typing import TypeVar

_T = TypeVar("_T")


# empty([]) -> True, empty({}) -> True, empty([0]) -> False
def empty(items: Sized) -> bool:
    """Whether a collection has no items. Clearer than `not items` when skimming."""
    return len(items) == 0


# is_in(..., [1, ..., 3]) -> True, is_in(x, [y, z]) -> False even when `x == y` builds a condition
def is_in(item: object, items: Iterable[object]) -> bool:
    """Whether `item` is one of `items`, by identity (the `is` keyword), never by `==`."""
    return any(other is item for other in items)


# unique([x, y, x]) -> (x, y)
def unique(items: Iterable[_T]) -> tuple[_T, ...]:
    """Drop repeated objects by identity, keeping the first of each in order.

    FIRE objects cannot be deduplicated with set() or `in`, because their `==` builds a condition.
    """
    return tuple({id(item): item for item in items}.values())


# require_name("a label", "User") -> "User", require_name("a label", "") -> TypeError
def require_name(what: str, name: object) -> str:
    """Return `name` if it is a non-empty string, else raise a TypeError that says `what` it was for.

    Node ids, labels, edge types and property keys are all names of this kind.
    """
    if (isinstance(name, str) and not empty(name)): return name
    else:                                           raise TypeError(f"{what} must be a non-empty string, got {name!r}")
