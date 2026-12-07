"""Pod object.

Pod - Atomic predicate expression (terminal/leaf node).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .logex import Logex
from collections.abc import Callable


class Pod(Logex):
    """A leaf Logex that wraps a predicate function.

        positive = Pod(lambda x: x > 0, "x > 0")
        5 == positive    # True

    Args:
        clo: Called with the value being tested; its result is read as a bool.
            Errors it raises propagate to the caller.
        desc: Text shown by repr(), inside parentheses.
    """
    def __init__(self, clo: Callable[[Any], object], desc: str) -> None:
        self._clo = clo
        self._desc = desc

    def __call__(self, value: object) -> bool:
        # Errors raised by the closure propagate; Nom's built-in comparisons
        # handle incomparable values themselves (see nom.NomPod)
        return bool(self._clo(value))

    def __repr__(self) -> str:
        return f"({self._desc})"

    def copy(self) -> Logex:
        return Pod(self._clo, self._desc)

