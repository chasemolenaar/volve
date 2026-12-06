"""Pod object.

Pod - Atomic predicate expression (terminal/leaf node).
"""

from .logex import Logex
from collections.abc import Callable


class Pod(Logex):
    """Atomic predicate for a Logex.

    The Pod class acts as the terminal node of the class tree which wraps a
    single predicate closure into an atomic Logex object.

    Arg:
        clo (Callable): Closure object for executing comparisons
        desc (str): String representation
    """
    def __init__(self, clo: Callable, desc: str) -> None:
        self._clo = clo
        self._desc = desc

    def __call__(self, value: object) -> bool:
        # Errors raised by the closure propagate; Nom's built-in comparisons
        # handle incomparable values themselves (see nom._comparison)
        return bool(self._clo(value))

    def __repr__(self) -> str:
        return f"({self._desc})"

    def copy(self) -> Logex:
        return Pod(self._clo, self._desc)

