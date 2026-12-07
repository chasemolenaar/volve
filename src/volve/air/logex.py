"""Logex (Logical Expressions).

Logex is the base class for a tree structure of nodes similar to an AST:
Logex - Base class for Logex objects
And   - Composite predicate for an AND of any number of Logexes (internal/branch node)
Or    - Composite predicate for an OR  of any number of Logexes (internal/branch node)
Xor   - Composite predicate for an XOR of any number of Logexes (true when an odd number match)
Not   - Composite predicate for the NOT of one Logex (internal/branch node)

Chains of the same junction are flattened, so `a & b & c` is one And with three
parts. That keeps long chains from hitting Python's recursion limit.
"""

# Postpone annotation evaluation: methods inside `Logex` annotate with `Logex`,
# which does not exist yet while the class body runs on Python 3.11-3.13.
from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import Any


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
        """Return True if `value` matches."""

    @abstractmethod
    def copy(self) -> Logex:
        """Return a new node with the same parts (the parts themselves are shared)."""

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
            flat.extend(part._parts if isinstance(part, _Junction) and type(part) is type(self) else (part,))
        self._parts: tuple[Logex, ...] = tuple(flat)

    # Binary view of the parts, for code written against the old two-child nodes
    # (FIRE reads `_left` / `_right`): And(a, b, c) is a & And(b, c).
    @property
    def _left(self) -> Logex:
        return self._parts[0]

    @property
    def _right(self) -> Logex:
        rest = self._parts[1:]
        return rest[0] if len(rest) == 1 else type(self)(*rest)

    def __call__(self, value: object) -> bool:
        return _compiled(self)(value)

    def __getstate__(self) -> dict[str, Any]:
        return _without_compiled(self)

    def __repr__(self) -> str:
        return _render(self)

    def copy(self) -> Logex:
        return type(self)(*self._parts)


class And(_Junction):
    """AND of Logex objects."""
    _symbol = "&"


class Or(_Junction):
    """OR of Logex objects."""
    _symbol = "|"


class Xor(_Junction):
    """XOR of Logex objects: true when an odd number of parts match."""
    _symbol = "^"


class Not(Logex):
    """Unary NOT Logex object wrapper."""
    def __init__(self, inner: Logex) -> None:
        self._inner = inner

    def __call__(self, value: object) -> bool:
        return _compiled(self)(value)

    def __getstate__(self) -> dict[str, Any]:
        return _without_compiled(self)

    def __invert__(self) -> Logex:
        return self._inner  # ~~x is x

    def __repr__(self) -> str:
        return _render(self)

    def copy(self) -> Logex:
        return Not(self._inner)


# Evaluation and repr walk the tree with an explicit stack, so a deeply nested
# mix of &, |, ^ and ~ can't hit Python's recursion limit. A subclass that
# overrides __call__ or __repr__ is treated as a leaf and asked directly.

def _walks(node: Logex, method: str) -> bool:
    """True if the stack walkers should expand node rather than ask it.

    And, Or, Xor and Not are walked unless a subclass overrides `method`
    ("__call__" or "__repr__"); any other Logex is a leaf."""
    cls = type(node)
    if issubclass(cls, _Junction):
        return getattr(cls, method) is getattr(_Junction, method)
    if issubclass(cls, Not):
        return getattr(cls, method) is getattr(Not, method)
    return False


def _children(node: Logex) -> tuple[Logex, ...]:
    """The parts of a junction, or the one inner Logex of a Not."""
    return node._parts if isinstance(node, _Junction) else (node._inner,)  # type: ignore[attr-defined]


_UNSET = object()


def _evaluate(root: Logex, value: object) -> bool:
    """Evaluate the tree under root for value, without recursion.

    Short-circuits And and Or like Python's `and` and `or`."""
    # Each frame: [node, index of the next child, running result]
    # And starts True; Or, Xor (a parity) and Not start False
    def start(node: Logex) -> bool:
        return _kind(node) is And

    stack: list[list[Any]] = [[root, 0, start(root)]]
    returned: object = _UNSET
    while True:
        frame = stack[-1]
        node, kind = frame[0], _kind(frame[0])
        if returned is not _UNSET:
            r, returned = returned, _UNSET
            if kind is Not:
                frame[2], frame[1] = not r, 1
            elif kind is And or kind is Or:  # short-circuits below
                frame[2] = r
            else:
                frame[2] ^= r
        children = _children(node)
        done = frame[1] == len(children) or (kind is And and not frame[2]) or (kind is Or and frame[2])
        if done:
            result = bool(frame[2])
            stack.pop()
            if not stack:
                return result
            returned = result
            continue
        child = children[frame[1]]
        frame[1] += 1
        if _walks(child, "__call__"):
            stack.append([child, 0, start(child)])
        else:
            returned = bool(child(value))


# Speed: the first call on a tree turns it into nested plain functions, which
# are cached on the node (`_fn`) and run far faster than the explicit stack.
# Calling them recurses once per level, so a tree deeper than _COMPILE_DEPTH
# keeps using the stack evaluator. A node's parts never change after it's
# built, so the cache can't go stale.

_COMPILE_DEPTH = 200


class _TooDeep(Exception):
    """Raised by _compile when a tree is deeper than _COMPILE_DEPTH."""


def _compiled(node: Logex) -> Callable[[object], bool]:
    """The compiled function for node, built on first use and cached on it.

    Trees too deep to compile fall back to the stack walker, _evaluate."""
    fn: Callable[[object], bool] | None = node.__dict__.get("_fn")
    if fn is None:
        try:
            fn = _compile(node, 0)
        except _TooDeep:
            def fn(value: object) -> bool:
                return _evaluate(node, value)
        node.__dict__["_fn"] = fn
    return fn


def _without_compiled(node: Logex) -> dict[str, Any]:
    """node's state without the cached function, for pickling and copying.

    The cached functions are closures, which can't be pickled or copied."""
    state = dict(node.__dict__)
    state.pop("_fn", None)
    return state


def _compile(node: Logex, depth: int) -> Callable[[object], bool]:
    """Turn the tree under node into nested closures, one per node.

    Below the root, a node whose class has its own __call__ is a leaf and is
    asked directly. The root itself is always compiled from its parts: it is the
    node whose __call__ is running, possibly through super() from a subclass's
    __call__, and asking it again would loop forever. Raises _TooDeep past
    _COMPILE_DEPTH levels.
    """
    if depth and not _walks(node, "__call__"):
        return node.__call__
    if depth > _COMPILE_DEPTH:
        raise _TooDeep
    fns = tuple(_compile(child, depth + 1) for child in _children(node))
    kind = _kind(node)
    if kind is Not:
        inner = fns[0]

        def not_(value: object) -> bool:
            return not inner(value)
        return not_
    if kind is And:
        def and_(value: object) -> bool:
            for f in fns:  # noqa: SIM110 - a loop is faster than all() over a generator
                if not f(value):
                    return False
            return True
        return and_
    if kind is Or:
        def or_(value: object) -> bool:
            for f in fns:  # noqa: SIM110 - a loop is faster than any() over a generator
                if f(value):
                    return True
            return False
        return or_

    def xor_(value: object) -> bool:  # true when an odd number of parts match
        result = False
        for f in fns:
            if f(value):
                result = not result
        return result
    return xor_


def _kind(node: Logex) -> type:
    """Which of And, Or, Xor or Not node is, so subclasses are handled too."""
    for kind in (And, Or, Xor, Not):
        if isinstance(node, kind):
            return kind
    raise TypeError(node)  # pragma: no cover


def _render(root: Logex) -> str:
    """Build the repr of the tree under root, without recursion."""
    # Post-order: render children first, then join them
    out: list[str] = []
    stack: list[tuple[Logex, bool]] = [(root, False)]
    while stack:
        node, expanded = stack.pop()
        if not _walks(node, "__repr__"):
            out.append(repr(node))
        elif not expanded:
            stack.append((node, True))
            stack.extend((child, False) for child in reversed(_children(node)))
        else:
            n = len(_children(node))
            parts, out[-n:] = out[-n:], []
            if isinstance(node, Not):
                out.append(f"~{parts[0]}")
            else:
                out.append("(" + f" {node._symbol} ".join(parts) + ")")  # type: ignore[attr-defined]
    return out[0]
