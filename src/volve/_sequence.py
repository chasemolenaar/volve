"""What volve treats as a sequence. Shared by AIR (Agex) and EARTH (MultiDimensional,
tree_unpack), so the two can't disagree."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Set
from typing import Any, TypeGuard

ATOMIC = (str, bytes, bytearray)  # indexable, but single values everywhere in volve


def is_sequence(obj: Any) -> TypeGuard[Collection[Any]]:
    """Lists, tuples and other sized, indexable collections: ranges, deques, numpy
    arrays, pandas Series. Not strings (single values), not mappings or sets, not a 0-d
    numpy array (it has no length), and not a pandas DataFrame, whose iteration gives
    column names: tables are left to WATER."""
    t = type(obj)
    if t is list or t is tuple:  # fast answers for the common types, before the ABC checks
        return True
    if t is dict or t is str:
        return False
    if isinstance(obj, (list, tuple)):
        return True
    if isinstance(obj, (*ATOMIC, Mapping, Set)) or hasattr(obj, "columns"):
        return False
    if not hasattr(obj, "__getitem__"):
        return False
    try:
        len(obj)
    except TypeError:
        return False
    return True


def is_mapping(obj: object) -> TypeGuard[Mapping[Any, Any]]:
    """Dicts and other Mappings: walked by key, sliced over their values."""
    return isinstance(obj, Mapping)
