"""How FIRE compares values.

``None`` is *unknown*, as in Cypher. Values of different kinds are never
equal and cannot be ordered, so ``True``, ``1`` and ``"1"`` stay distinct even though
Python would treat the first two as equal.
"""

from collections.abc import Callable
from datetime import date, datetime
from decimal import Decimal
from typing import Any

_KIND_ORDER = ("boolean", "number", "string", "date", "datetime", "node", "edge", "list")


def plain(value: object) -> object:
    """A scalar as the exact built-in type that FIRE stores and compares.

    Subclasses (``str`` and ``int`` enums, NumPy scalars, pandas Timestamps) become their
    base type. Raises ``ValueError`` for a value that cannot be stored exactly.
    Anything else is returned unchanged.
    """
    dtype = getattr(value, "dtype", None)
    if type(value).__module__ == "numpy" and dtype is not None and dtype.kind in "biuf" and dtype.itemsize <= 8:
        # Without importing NumPy, which the core does not need.
        value = value.item()  # type: ignore[attr-defined]
    if isinstance(value, datetime):
        if value != value:  # pandas NaT, which claims to be a datetime
            raise ValueError("NaT (a missing time) is not a value; use None")
        if value.utcoffset() is not None:
            raise ValueError("timezone-aware datetimes are not supported yet")
        if getattr(value, "nanosecond", 0):
            raise ValueError("datetimes finer than a microsecond are not supported")
        if type(value) is datetime:
            return value
        return datetime(value.year, value.month, value.day, value.hour, value.minute, value.second, value.microsecond)
    if isinstance(value, date):
        return value if type(value) is date else date(value.year, value.month, value.day)
    if isinstance(value, str):
        text = str.__str__(value)  # not str(value): a str enum would give "Name.MEMBER"
        try:
            text.encode("utf-8")
        except UnicodeEncodeError:
            raise ValueError("strings with unpaired surrogate characters are not supported") from None
        return text
    for base in (bool, int, float, Decimal):
        if isinstance(value, base):
            if type(value) is base:
                return value
            return int.__int__(value) if base is int else base(value)  # type: ignore[arg-type]
    return value


def kind(value: object) -> str:
    """The kind of a value: boolean, number, string, date, datetime, list, node or edge."""
    # bool before int, and datetime before date: each is a subclass of the other.
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float, Decimal)):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, datetime):
        return "datetime"
    if isinstance(value, date):
        return "date"
    if isinstance(value, list):
        return "list"
    from .graph import Edge, Node
    if isinstance(value, Node):
        return "node"
    if isinstance(value, Edge):
        return "edge"
    raise TypeError(f"unsupported value: {value!r}")


def equals(left: object, right: object) -> bool | None:
    """Numbers compare exactly, as in Python: ``Decimal('0.1') != 0.1``."""
    if left is None or right is None:
        return None
    if kind(left) != kind(right):
        return False
    return bool(left == right)


def ordered(compare: Callable[[Any, Any], bool], left: object, right: object) -> bool | None:
    """Apply an ordering such as ``<``; unknown for nulls, mixed kinds, nodes, edges and lists."""
    if left is None or right is None:
        return None
    if kind(left) != kind(right) or kind(left) in ("node", "edge", "list"):
        return None
    return compare(left, right)


def arithmetic(op: str, left: Any, right: Any) -> object:
    """``+ - * /`` on numbers. Anything else, including division by zero, is unknown."""
    if left is None or right is None or kind(left) != "number" or kind(right) != "number":
        return None
    if op == "/":
        return None if right == 0 else float(left) / float(right)
    # Python cannot mix Decimal and float, so a float on either side makes both floats.
    if isinstance(left, float) or isinstance(right, float):
        left, right = float(left), float(right)
    if op == "+":
        return left + right
    if op == "-":
        return left - right
    if op == "*":
        return left * right
    raise ValueError(f"unknown operator {op!r}")


def distinct_key(value: object) -> tuple[object, ...]:
    """A hashable identity for DISTINCT, grouping and equality of properties."""
    if value is None:
        return ("null",)
    name = kind(value)
    if name in ("node", "edge"):
        return (name, value.id)  # type: ignore[attr-defined]
    if name == "list":
        return (name, tuple(distinct_key(item) for item in value))  # type: ignore[attr-defined]
    return (name, value)


def sort_key(value: object) -> tuple[object, ...]:
    """A total order for ORDER BY. Nulls sort last ascending and first descending (Cypher)."""
    if value is None:
        return (1,)
    name = kind(value)
    if name in ("node", "edge"):
        return (0, _KIND_ORDER.index(name), value.id)  # type: ignore[attr-defined]
    if name == "list":
        return (0, _KIND_ORDER.index(name), tuple(sort_key(item) for item in value))  # type: ignore[attr-defined]
    return (0, _KIND_ORDER.index(name), value)
