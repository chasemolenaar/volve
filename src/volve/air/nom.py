"""Nom object.

Anonymous logex 'function' declaration (similar to a lambda expression).
"""

import operator

from .logex import Logex
from .pod import Pod

_OPERATORS = {
    "<": operator.lt, ">": operator.gt, "<=": operator.le,
    ">=": operator.ge, "==": operator.eq, "!=": operator.ne,
}


class NomPod(Pod):
    """A Pod built by a Nom, which also remembers its operator and operand.

    It behaves like a Pod. The `op` and `operand` attributes let other code
    (FIRE, in #5) read the comparison instead of only being able to call it.
    A value that can't be compared (e.g. 'a' < 5), or a missing one such as
    pandas' NA, does not match. Only these
    built-in comparisons hide TypeError: errors in a hand-written Pod
    closure still propagate.
    """
    def __init__(self, op: str, operand: object) -> None:
        if isinstance(operand, (Nom, Logex)):
            raise TypeError(f"_ {op} {operand!r} compares two patterns; compare _ with a value")
        compare = _OPERATORS[op]

        def clo(value):
            try:
                # bool() inside the try: pandas' NA raises TypeError when asked
                # for a truth value, and a missing value is no match
                return bool(compare(value, operand))
            except TypeError:
                return False

        super().__init__(clo, f"_ {op} {operand!r}")
        self.op, self.operand = op, operand

    def copy(self) -> Logex:
        return NomPod(self.op, self.operand)

    def __reduce__(self):
        # The comparison closure can't be pickled; op and operand rebuild it
        return NomPod, (self.op, self.operand)

_OPERATORS = {
    "<": operator.lt, ">": operator.gt, "<=": operator.le,
    ">=": operator.ge, "==": operator.eq, "!=": operator.ne,
}


class NomPod(Pod):
    """A Pod built by a Nom, which also remembers its operator and operand.

    It behaves like a Pod. The `op` and `operand` attributes let other code
    (FIRE, in #5) read the comparison instead of only being able to call it.
    A value that can't be compared (e.g. 'a' < 5), or a missing one such as
    pandas' NA, does not match. Only these
    built-in comparisons hide TypeError: errors in a hand-written Pod
    closure still propagate.
    """
    def __init__(self, op: str, operand: object) -> None:
        if isinstance(operand, (Nom, Logex)):
            raise TypeError(f"_ {op} {operand!r} compares two patterns; compare _ with a value")
        compare = _OPERATORS[op]

        def clo(value):
            try:
                # bool() inside the try: pandas' NA raises TypeError when asked
                # for a truth value, and a missing value is no match
                return bool(compare(value, operand))
            except TypeError:
                return False

        super().__init__(clo, f"_ {op} {operand!r}")
        self.op, self.operand = op, operand

    def copy(self) -> Logex:
        return NomPod(self.op, self.operand)

    def __reduce__(self):
        # The comparison closure can't be pickled; op and operand rebuild it
        return NomPod, (self.op, self.operand)


class Nom:
    """Nominal object (anonymous Pod value).

    Can be assigned to a variable and used to construct Pod objects by
    implicitly coercing logical expressions.

    _ is the recommended convention
    For example: _ = Nom()
    """
    __hash__ = object.__hash__

    def __lt__(self, other) -> Logex:
        return NomPod("<", other)

    def __gt__(self, other) -> Logex:
        return NomPod(">", other)

    def __le__(self, other) -> Logex:
        return NomPod("<=", other)

    def __ge__(self, other) -> Logex:
        return NomPod(">=", other)

    def __eq__(self, other) -> Logex:  # type: ignore[override]
        return NomPod("==", other)

    def __ne__(self, other) -> Logex:  # type: ignore[override]
        return NomPod("!=", other)

    def __repr__(self) -> str:
        return "_"
