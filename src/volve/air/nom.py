"""Nom object.

Anonymous logex 'function' declaration (similar to a lambda expression).
"""

from .pod import Pod
from .logex import Logex


class Nom:
    """Nominal object (anonymous Pod value).

    Can be assigned to a variable and used to construct Pod objects by
    implicitly coercing logical expressions.

    _ is the recommended convention
    For example: _ = Nom()
    """
    __hash__ = object.__hash__

    def __lt__(self, other) -> Logex:
        return Pod(lambda v: v < other, f"_ < {other!r}")

    def __gt__(self, other) -> Logex:
        return Pod(lambda v: v > other, f"_ > {other!r}")

    def __le__(self, other) -> Logex:
        return Pod(lambda v: v <= other, f"_ <= {other!r}")

    def __ge__(self, other) -> Logex:
        return Pod(lambda v: v >= other, f"_ >= {other!r}")

    def __eq__(self, other) -> Logex:  # type: ignore[override]
        return Pod(lambda v: v == other, f"_ == {other!r}")

    def __ne__(self, other) -> Logex:  # type: ignore[override]
        return Pod(lambda v: v != other, f"_ != {other!r}")

    def __repr__(self) -> str:
        return "_"
