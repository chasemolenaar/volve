"""Nom object.

Anonymous logex 'function' declaration (similar to a lambda expression).
"""

import operator

from .pod import Pod
from .logex import Logex


def _comparison(op, symbol: str, other) -> Logex:
    """Pod for `_ <symbol> other`. A value that can't be compared (e.g. 'a' < 5)
    does not match. Only these built-in comparisons hide TypeError: errors in a
    hand-written Pod closure still propagate."""
    def clo(value):
        try:
            return op(value, other)
        except TypeError:
            return False
    return Pod(clo, f"_ {symbol} {other!r}")


class Nom:
    """Nominal object (anonymous Pod value).

    Can be assigned to a variable and used to construct Pod objects by
    implicitly coercing logical expressions.

    _ is the recommended convention
    For example: _ = Nom()
    """
    __hash__ = object.__hash__

    def __lt__(self, other) -> Logex:
        return _comparison(operator.lt, "<", other)

    def __gt__(self, other) -> Logex:
        return _comparison(operator.gt, ">", other)

    def __le__(self, other) -> Logex:
        return _comparison(operator.le, "<=", other)

    def __ge__(self, other) -> Logex:
        return _comparison(operator.ge, ">=", other)

    def __eq__(self, other) -> Logex:  # type: ignore[override]
        return _comparison(operator.eq, "==", other)

    def __ne__(self, other) -> Logex:  # type: ignore[override]
        return _comparison(operator.ne, "!=", other)

    def __repr__(self) -> str:
        return "_"
