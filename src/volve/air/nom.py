"""Nom object.

Anonymous logex 'function' declaration (similar to a lambda expression).
"""

import operator

from .pod import Pod
from .logex import Logex

_OPERATORS = {"<": operator.lt, ">": operator.gt, "<=": operator.le, ">=": operator.ge}


class NomPod(Pod):
    """A Pod built by a Nom which also remembers its operator and operand.

    It behaves exactly like a Pod. The two extra attributes let FIRE read the
    comparison instead of only being able to call it.
    """
    def __init__(self, op: str, operand: object) -> None:
        compare = _OPERATORS[op]
        super().__init__(lambda v: compare(v, operand), f"_ {op} {operand!r}")
        self.op, self.operand = op, operand

    def copy(self) -> Logex:
        return NomPod(self.op, self.operand)


class Nom:
    """Nominal object (anonymous Pod value).

    Can be assigned to a variable and used to construct Pod objects by
    implicitly coercing logical expressions.

    _ is the recommended convention
    For example: _ = Nom()
    """
    def __lt__(self, other: object) -> Logex:
        return NomPod("<", other)

    def __gt__(self, other: object) -> Logex:
        return NomPod(">", other)

    def __le__(self, other: object) -> Logex:
        return NomPod("<=", other)

    def __ge__(self, other: object) -> Logex:
        return NomPod(">=", other)
