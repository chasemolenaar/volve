"""What volve treats as a sequence. Shared by AIR (Agex) and EARTH (MultiDimensional,
tree_unpack), so the two can't disagree."""

from collections.abc import Mapping, Set

ATOMIC = (str, bytes, bytearray)  # indexable, but single values everywhere in volve


def is_sequence(obj) -> bool:
    """Lists, tuples and other sized, indexable collections: ranges, deques, numpy
    arrays, pandas Series. Not strings (single values), not mappings or sets, not a 0-d
    numpy array (it has no length), and not a pandas DataFrame, whose iteration gives
    column names: tables are left to WATER."""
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


def is_mapping(obj) -> bool:
    """Dicts and other Mappings: walked by key, sliced over their values."""
    return isinstance(obj, Mapping)
