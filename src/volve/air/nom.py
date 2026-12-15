"""Nom object.

Anonymous logex 'function' declaration (similar to a lambda expression).
"""

from collections.abc import Callable
from operator import ge, gt, le, lt

from .pod import Pod
from .logex import Logex

_OPERATORS = {"<": lt, ">": gt, "<=": le, ">=": ge}


class NomPod(Pod):
    """A Pod built by a Nom which also remembers its operator and operand.

    It behaves exactly like a Pod. The two extra attributes let FIRE read the
    comparison instead of only being able to call it.
    """
    def __init__(self, op: str, operand: object) -> None:
        compare = _OPERATORS[op]
        super().__init__(lambda v: compare(v, operand), f"_ {op} {operand!r}")
        self.op, self.operand = op, operand

    def copy(self) -> Logex: return NomPod(self.op, self.operand)


# _ < 5 -> NomPod("<", 5)
def _pod(op: str) -> Callable[["Nom", object], Logex]: return lambda self, other: NomPod(op, other)


class Nom:
    """Nominal object (anonymous Pod value).

    Can be assigned to a variable and used to construct Pod objects by
    implicitly coercing logical expressions.

    _ is the recommended convention
    For example: _ = Nom()
    """
    # Build a Pod when comparison operator (<, >, <=, >=)
    __lt__ = _pod("<")
    __gt__ = _pod(">")
    __le__ = _pod("<=")
    __ge__ = _pod(">=")
