"""Nom: the `_` placeholder that turns comparisons into Logex patterns.

    _ = Nom()
    adult = (_ >= 18) & (_ < 65)   # a Logex, like lambda x: 18 <= x < 65
    30 == adult                    # True

Each comparison with `_` returns a NomPod, a Pod that also records its
operator and operand.
"""

import operator
import reprlib
from decimal import InvalidOperation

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
    pandas' NA, does not match. So does a Decimal NaN, whose ordering comparisons
    raise InvalidOperation. Only these built-in comparisons hide those errors:
    errors in a hand-written Pod closure still propagate.

    A comparison that gives a whole array (`_ > 0` on a numpy array) has no
    single answer, so it raises a TypeError that says what to use instead.
    """
    def __init__(self, op: str, operand: object) -> None:
        if isinstance(operand, (Nom, Logex)):
            raise TypeError(f"_ {op} {operand!r} compares two patterns; compare _ with a value")
        compare = _OPERATORS[op]

        def clo(value):
            try:
                result = compare(value, operand)
            except (TypeError, InvalidOperation):  # e.g. 'a' < 5, Decimal('NaN') < 1
                return False
            try:
                return bool(result)
            except TypeError:  # pandas' NA has no truth value: a missing value is no match
                return False
            except ValueError:
                if not hasattr(result, "__len__"):
                    raise
                # An array or Series compared item by item: all items? any? Don't guess.
                raise TypeError(
                    f"_ {op} {reprlib.repr(operand)} on {reprlib.repr(value)} gave one answer per "
                    "item, not a single True or False. Match items one by one with Agex([...]), "
                    "or say what you mean with a Pod, e.g. Pod(lambda a: (a > 0).all(), 'all > 0')."
                ) from None

        super().__init__(clo, f"_ {op} {operand!r}")
        self.op, self.operand = op, operand

    def copy(self) -> Logex:
        return NomPod(self.op, self.operand)

    def __reduce__(self):
        # The comparison closure can't be pickled; op and operand rebuild it
        return NomPod, (self.op, self.operand)


class Nom:
    """A placeholder for "the value being tested", like a lambda's argument.

    Comparing a Nom builds a Logex instead of returning a bool:

        _ = Nom()                     # `_` is the convention
        adult = (_ >= 18) & (_ < 65)  # like lambda x: 18 <= x < 65
        30 == adult                   # True

    All six comparisons work (`<`, `<=`, `>`, `>=`, `==`, `!=`). Chained
    comparisons such as `18 <= _ < 65` don't, because Python joins them with
    `and`; Logex raises a TypeError rather than drop half the condition.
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
