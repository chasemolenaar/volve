"""Logex (Logical Expressions).

Logex is the base class for a tree structure of nodes similar to an AST:
Logex - Base class for Logex objects
And   - Composite predicate for an AND of any number of Logexes (internal/branch node)
Or    - Composite predicate for an OR  of any number of Logexes (internal/branch node)
Xor   - Composite predicate for an XOR of any number of Logexes (true when an odd number match)
Not   - Atomic    predicate for unary  NOT expression (internal/branch node)

Chains of the same junction are flattened, so `a & b & c` is one And with three
parts. That keeps long chains from hitting Python's recursion limit.
"""

# Postpone annotation evaluation: methods inside `Logex` annotate with `Logex`,
# which does not exist yet while the class body runs on Python 3.11-3.13.
from __future__ import annotations

from abc import ABC, abstractmethod


class Logex(ABC):
    """Logex base class.

    `value == logex` (or `logex == value`) tests whether value matches.
    Combine with `&`, `|`, `^` and `~`. The keywords `and`, `or`, `not` and
    chained comparisons (`18 < _ < 65`) cannot be overloaded, so a Logex
    refuses to be used as a bool rather than silently dropping a condition.
    """
    __hash__ = object.__hash__

    @abstractmethod
    def __call__(self, value: object) -> bool:
        pass

    @abstractmethod
    def copy(self) -> Logex:
        pass

    def __bool__(self) -> bool:
        raise TypeError(
            f"The truth value of a Logex {self!r} is ambiguous. "
            "Use `value == logex` to test a value, and `&`, `|`, `^`, `~` "
            "instead of `and`, `or`, `not` or chained comparisons "
            "(write `(18 < _) & (_ < 65)`, not `18 < _ < 65`)."
        )

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Logex):
            return NotImplemented
        return self(other)

    def __ne__(self, other: object) -> bool:
        if isinstance(other, Logex):
            return NotImplemented
        return not self(other)

    # Junctions only combine Logexes. Returning NotImplemented for anything else
    # makes `(_ > 1) & 5` fail right away with "unsupported operand type(s)".
    def __and__(self, other: Logex) -> Logex:
        return And(self, other) if isinstance(other, Logex) else NotImplemented

    def __or__(self, other: Logex) -> Logex:
        return Or(self, other) if isinstance(other, Logex) else NotImplemented

    def __xor__(self, other: Logex) -> Logex:
        return Xor(self, other) if isinstance(other, Logex) else NotImplemented

    def __invert__(self) -> Logex:
        return Not(self)


class _Junction(Logex):
    """Shared base for And/Or/Xor: holds a flat tuple of parts."""
    _symbol = ""

    def __init__(self, *parts: Logex) -> None:
        flat: list[Logex] = []
        for part in parts:
            # Flatten only the same junction type: (a & b) & c -> And(a, b, c)
            flat.extend(part._parts if type(part) is type(self) else (part,))  # type: ignore[attr-defined]
        self._parts = tuple(flat)

    def __repr__(self) -> str:
        return "(" + f" {self._symbol} ".join(repr(p) for p in self._parts) + ")"

    def copy(self) -> Logex:
        return type(self)(*self._parts)


class And(_Junction):
    """AND of Logex objects."""
    _symbol = "&"

    def __call__(self, value: object) -> bool:
        return all(part(value) for part in self._parts)


class Or(_Junction):
    """OR of Logex objects."""
    _symbol = "|"

    def __call__(self, value: object) -> bool:
        return any(part(value) for part in self._parts)


class Xor(_Junction):
    """XOR of Logex objects: true when an odd number of parts match."""
    _symbol = "^"

    def __call__(self, value: object) -> bool:
        return sum(bool(part(value)) for part in self._parts) % 2 == 1


class Not(Logex):
    """Unary NOT Logex object wrapper."""
    def __init__(self, inner: Logex) -> None:
        self._inner = inner

    def __call__(self, value: object) -> bool:
        return not self._inner(value)

    def __repr__(self) -> str:
        return f"~{self._inner!r}"

    def copy(self) -> Logex:
        return Not(self._inner)
