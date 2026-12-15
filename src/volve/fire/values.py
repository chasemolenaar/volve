"""How FIRE compares values.

`None` is *unknown*, as in Cypher. Values of different kinds are never equal and cannot be
ordered, so `True`, `1` and `"1"` stay distinct even though Python treats the first two as equal.
"""

from collections.abc import Callable
from datetime import date, datetime
from decimal import Decimal
from operator import add, eq, ge, gt, le, lt, mul, ne, sub, truediv
from typing import Any

# Each operator symbol FIRE accepts, and the built-in function that computes it
OPERATORS: dict[str, Callable[[Any, Any], Any]] = {
    "==": eq, "!=": ne, "<": lt, "<=": le, ">": gt, ">=": ge,
    "+": add, "-": sub, "*": mul, "/": truediv,
}

# The order in which ORDER BY sorts values of different kinds
KIND_ORDER = ["boolean", "number", "string", "date", "datetime", "node", "edge", "list"]


class _ScalarType(type):
    """Makes `isinstance(value, Scalar)`, `case Scalar():` and `value in Scalar` test for a scalar."""
    TYPES = (bool, int, float, Decimal, str, date, datetime)

    def __instancecheck__(cls, value: object) -> bool: return isinstance(value, cls.TYPES)
    def __contains__(cls, value: object) -> bool:      return isinstance(value, cls.TYPES)


class Scalar(metaclass=_ScalarType):
    """A single value a property can hold: bool, int, float, Decimal, str, date or datetime.

    Never instantiated; it only names the group of types, for matching and membership.
    """


# plain(np.int64(42)) -> 42, plain(Color.RED) -> "red", plain(pd.NaT) -> ValueError
def plain(value: object) -> object:
    """Normalize a scalar to the exact built-in type FIRE stores and compares.

    Subclasses (str and int enums, NumPy scalars, pandas Timestamps) become their base type, so
    equality and hashing behave like the built-in. Raises ValueError for a value that cannot be
    stored exactly. Anything that is not a scalar is returned unchanged.
    """
    # Unpack NumPy scalars without importing NumPy, which the core does not need
    dtype = getattr(value, "dtype", None)
    if (type(value).__module__ == "numpy"
    and dtype is not None
    and dtype.kind in "biuf"
    and dtype.itemsize <= 8):
        value = value.item()  # type: ignore[attr-defined]

    match value:
        # Validate and normalize datetimes (a pandas NaT claims to be one, and is not equal to itself)
        case datetime():
            if (value != value):                  raise ValueError("NaT (a missing time) is not a value; use None")
            if (value.utcoffset() is not None):   raise ValueError("timezone-aware datetimes are not supported yet")
            if (getattr(value, "nanosecond", 0)): raise ValueError("datetimes finer than a microsecond "
                                                                   "are not supported")
            if (type(value) is datetime):          return value
            return datetime(
                value.year, value.month, value.day,
                value.hour, value.minute, value.second, value.microsecond,
            )

        # Normalize dates
        case date():
            if (type(value) is date): return value
            else:                     return date(value.year, value.month, value.day)

        # Extract and validate the underlying string (str(value) would give "Name.MEMBER" for a str enum)
        case str():
            text = str.__str__(value)
            try:
                text.encode("utf-8")
            except UnicodeEncodeError:
                raise ValueError("strings with unpaired surrogate characters are not supported") from None
            return text

        # Normalize numeric subclasses (bool before int, since bool is an int)
        case bool():    return value
        case int():     return int.__int__(value)
        case float():   return float(value)
        case Decimal(): return Decimal(value)

        # Leave anything else for the caller to accept or reject
        case _:         return value


# kind(True) -> "boolean", kind(1.5) -> "number", kind(alice) -> "node"
def kind(value: object) -> str:
    """The kind of a value, which decides what it can be compared with."""
    from .graph import Edge, Node

    # bool before int, and datetime before date, since each is a subclass of the other
    match value:
        case bool():                      return "boolean"
        case int() | float() | Decimal(): return "number"
        case str():                       return "string"
        case datetime():                  return "datetime"
        case date():                      return "date"
        case list():                      return "list"
        case Node():                      return "node"
        case Edge():                      return "edge"
        case _:                           raise TypeError(f"unsupported value: {value!r}")


# negate(True) -> False, negate(None) -> None
def negate(truth: bool | None) -> bool | None:
    """Three-valued NOT: the negation of unknown is unknown."""
    match truth:
        case None: return None   # ~None  === None
        case _:    return not truth


# equals(1, 1.0) -> True, equals(1, True) -> False, equals(None, 1) -> None
def equals(left: object, right: object) -> bool | None:
    """Equality across kinds. Numbers compare exactly, as in Python: `Decimal('0.1') != 0.1`."""
    if (left is None or right is None): return None    # unknown == A  === unknown
    if (kind(left) != kind(right)):     return False   # values of different kinds are never equal
    else:                               return bool(left == right)


# ordered(lt, 1, 2) -> True, ordered(lt, 1, "2") -> None
def ordered(compare: Callable[[Any, Any], bool], left: object, right: object) -> bool | None:
    """Apply an ordering such as `<`; unknown for nulls, mixed kinds, nodes, edges and lists."""
    if (left is None or right is None):           return None
    if (kind(left) != kind(right)):               return None
    if (kind(left) in ["node", "edge", "list"]):  return None
    else:                                         return compare(left, right)


# arithmetic("*", 2, 3.5) -> 7.0, arithmetic("/", 1, 0) -> None, arithmetic("+", 1, "a") -> None
def arithmetic(op: str, left: Any, right: Any) -> object:
    """`+ - * /` on numbers. Anything else, including division by zero, is unknown."""
    if (left is None or right is None):                     return None
    if (kind(left) != "number" or kind(right) != "number"): return None
    if (op == "/" and right == 0):                          return None
    if (op == "/"):                                         return float(left) / float(right)

    # Python cannot mix Decimal and float, so a float on either side makes both floats
    if (isinstance(left, float) or isinstance(right, float)):
        left, right = float(left), float(right)
    match op:
        case "+" | "-" | "*": return OPERATORS[op](left, right)
        case _:               raise ValueError(f"unknown operator {op!r}")


# distinct_key(1) -> ("number", 1), distinct_key(True) -> ("boolean", True), distinct_key(alice) -> ("node", "a")
def distinct_key(value: object) -> tuple[object, ...]:
    """A hashable identity for DISTINCT, grouping and property equality, so `True` and `1` stay apart."""
    from .graph import Edge, Node

    match value:
        case None:            return ("null",)
        case Node() | Edge(): return (kind(value), value.id)
        case list():          return ("list", tuple(distinct_key(item) for item in value))
        case _:               return (kind(value), value)


# sorted([2, None, "a", 1], key=sort_key) -> [1, 2, "a", None]
def sort_key(value: object) -> tuple[object, ...]:
    """A total order for ORDER BY: by kind, then value. Nulls sort last ascending, first descending (Cypher)."""
    from .graph import Edge, Node

    match value:
        case None:            return (1,)
        case Node() | Edge(): return (0, KIND_ORDER.index(kind(value)), value.id)
        case list():          return (0, KIND_ORDER.index("list"), tuple(sort_key(item) for item in value))
        case _:               return (0, KIND_ORDER.index(kind(value)), value)
