"""Value expressions and conditions.

Nothing here runs when it is written. ``user['name'] == 'Alice'`` builds a
:class:`Comparison`, which is a :class:`~volve.air.logex.Logex` and is evaluated later
against variable bindings.

Conditions use three-valued logic: ``truth()`` returns True, False or None (unknown).
Calling a condition returns True only when its truth is True.
"""

from __future__ import annotations

import copy
import operator
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, NoReturn, TypeAlias, cast

from ..air.agex import Agex
from ..air.logex import And, Logex, Not, Or
from ..air.nom import Nom, NomPod
from ..air.oh import Oh
from . import values
from .graph import SCALAR_TYPES, Edge, Node

if TYPE_CHECKING:
    from .pattern import Pattern

Bindings: TypeAlias = Mapping["Variable", Node | Edge | None]
"""What a variable is bound to: a node, an edge, or None when an optional part found nothing."""

ALIAS_HINT = (
    "a bare label is not a variable. `(a:=User)` and `(b:=User)` bind the same object to both "
    "names; call the label to get distinct variables: `(a:=User())`."
)

_ORDERINGS = {"<": operator.lt, ">": operator.gt, "<=": operator.le, ">=": operator.ge}


class Expr:
    """Something that has a value once variables are bound."""

    __hash__ = object.__hash__

    def evaluate(self, env: Bindings) -> object:
        """The value under these bindings; None when it is unknown."""
        raise NotImplementedError

    def key(self) -> tuple[object, ...]:
        """Structural identity: two references to the same property have the same key."""
        raise NotImplementedError

    def variables(self) -> set[Variable]:
        """The variables this expression reads."""
        raise NotImplementedError

    # Comparisons build conditions instead of returning bool, hence the ignores.
    def __eq__(self, other: object) -> Condition:  # type: ignore[override]
        return compare(self, "==", other)

    def __ne__(self, other: object) -> Condition:  # type: ignore[override]
        return compare(self, "!=", other)

    def __lt__(self, other: object) -> Condition:
        return compare(self, "<", other)

    def __le__(self, other: object) -> Condition:
        return compare(self, "<=", other)

    def __gt__(self, other: object) -> Condition:
        return compare(self, ">", other)

    def __ge__(self, other: object) -> Condition:
        return compare(self, ">=", other)

    def __add__(self, other: object) -> Arithmetic:
        return Arithmetic("+", self, other)

    def __radd__(self, other: object) -> Arithmetic:
        return Arithmetic("+", other, self)

    def __sub__(self, other: object) -> Arithmetic:
        return Arithmetic("-", self, other)

    def __rsub__(self, other: object) -> Arithmetic:
        return Arithmetic("-", other, self)

    def __mul__(self, other: object) -> Arithmetic:
        return Arithmetic("*", self, other)

    def __rmul__(self, other: object) -> Arithmetic:
        return Arithmetic("*", other, self)

    def __truediv__(self, other: object) -> Arithmetic:
        return Arithmetic("/", self, other)

    def __rtruediv__(self, other: object) -> Arithmetic:
        return Arithmetic("/", other, self)

    # In selection position a sign means sort order, as in docs/ideas.py.
    def __neg__(self) -> OrderKey:
        return OrderKey(self, descending=True)

    def __pos__(self) -> OrderKey:
        return OrderKey(self, descending=False)

    def __bool__(self) -> NoReturn:
        raise TypeError(
            "a query expression has no truth value yet. Use & | ~ instead of and/or/not, "
            "and write `(x >= 1) & (x < 5)` instead of `1 <= x < 5`.")

    def __iter__(self) -> NoReturn:
        raise TypeError(
            "a query expression cannot be unpacked or iterated: that would happen before the "
            "query runs. Use collect(x) instead of {*x}.")


class Variable(Expr):
    """A pattern variable, bound to a node or an edge. Identity is the Python object."""

    def evaluate(self, env: Bindings) -> object:
        return env.get(self)

    def key(self) -> tuple[object, ...]:
        return ("variable", id(self))

    def variables(self) -> set[Variable]:
        return {self}


class PropertyRef(Expr):
    """``var['name']``. Called with a target it is instead an undirected hop."""

    def __init__(self, variable: Variable, name: str) -> None:
        self.variable, self.name = variable, name

    def evaluate(self, env: Bindings) -> object:
        element = env.get(self.variable)
        return None if element is None else element.properties.get(self.name)

    def key(self) -> tuple[object, ...]:
        return ("property", id(self.variable), self.name)

    def variables(self) -> set[Variable]:
        return {self.variable}

    def __call__(self, target: object = None) -> Distinct | Pattern:
        if isinstance(target, Nom):
            return Distinct(self)
        from .pattern import hop_from
        return hop_from(self.variable, self.name, "any", target)

    def __getitem__(self, item: object) -> NoReturn:
        raise TypeError("nested properties are not supported; to follow a relationship, call it: x['R'](y)")

    def __repr__(self) -> str:
        return f"{self.variable!r}[{self.name!r}]"


def _operand(value: object) -> object:
    """Check one side of an arithmetic expression: a property, arithmetic, or a scalar."""
    value = values.plain(value)
    if isinstance(value, Expr):
        if isinstance(value, (Aggregate, Distinct, Variable)):
            raise TypeError(f"{value!r} cannot be used in arithmetic")
        return value
    if isinstance(value, SCALAR_TYPES):
        return value
    raise TypeError(f"unsupported operand: {value!r}")


def value_of(operand: object, env: Bindings) -> object:
    """Evaluate an operand, which is an expression or a constant."""
    return operand.evaluate(env) if isinstance(operand, Expr) else operand


def key_of(operand: object) -> tuple[object, ...]:
    """Structural identity of an operand, which is an expression or a constant."""
    return operand.key() if isinstance(operand, Expr) else ("constant", values.distinct_key(operand))


class Arithmetic(Expr):
    """Binary arithmetic on properties and constants."""

    def __init__(self, op: str, left: object, right: object) -> None:
        self.op, self.left, self.right = op, _operand(left), _operand(right)

    def evaluate(self, env: Bindings) -> object:
        return values.arithmetic(self.op, value_of(self.left, env), value_of(self.right, env))

    def key(self) -> tuple[object, ...]:
        return ("arithmetic", self.op, key_of(self.left), key_of(self.right))

    def variables(self) -> set[Variable]:
        return {v for side in (self.left, self.right) if isinstance(side, Expr) for v in side.variables()}

    def __repr__(self) -> str:
        return f"({self.left!r} {self.op} {self.right!r})"


class Distinct(Expr):
    """``x(_)``: the sketches' spelling of DISTINCT."""

    def __init__(self, inner: Expr) -> None:
        self.inner = inner

    def evaluate(self, env: Bindings) -> object:
        return self.inner.evaluate(env)

    def key(self) -> tuple[object, ...]:
        return self.inner.key()

    def variables(self) -> set[Variable]:
        return self.inner.variables()

    def __repr__(self) -> str:
        return f"{self.inner!r}(_)"


class Aggregate(Expr):
    """A value computed over a group of matches. Evaluated by the projection layer."""

    # The functions whose Python name differs from Cypher's.
    _SPELLINGS = {"sum": "total", "min": "least", "max": "greatest"}

    @property
    def spelling(self) -> str:
        return self._SPELLINGS.get(self.function, self.function)

    def __init__(self, function: str, argument: Expr | None, distinct: bool = False) -> None:
        if isinstance(argument, Distinct):
            argument, distinct = argument.inner, True
        if argument is not None and (not isinstance(argument, Expr) or isinstance(argument, Aggregate)):
            name = self._SPELLINGS.get(function, function)
            raise TypeError(f"{name}() takes a variable, property or arithmetic expression, got {argument!r}")
        self.function, self.argument, self.distinct = function, argument, distinct

    def evaluate(self, env: Bindings) -> NoReturn:
        raise TypeError(f"{self.spelling}() can only be selected or ordered by, not evaluated per match")

    def key(self) -> tuple[object, ...]:
        argument = None if self.argument is None else self.argument.key()
        return ("aggregate", self.function, argument, self.distinct)

    def variables(self) -> set[Variable]:
        return set() if self.argument is None else self.argument.variables()

    def __repr__(self) -> str:
        return f"{self.spelling}({'*' if self.argument is None else repr(self.argument)})"


def count(argument: Expr | None = None) -> Aggregate:
    """Number of non-null values; with no argument, the number of matches."""
    return Aggregate("count", argument)


def collect(argument: Expr) -> Aggregate:
    """The non-null values as a list."""
    return Aggregate("collect", argument)


def total(argument: Expr) -> Aggregate:
    """Sum of the non-null values (Cypher's sum); 0 when there are none."""
    return Aggregate("sum", argument)


def least(argument: Expr) -> Aggregate:
    """Smallest non-null value (Cypher's min)."""
    return Aggregate("min", argument)


def greatest(argument: Expr) -> Aggregate:
    """Largest non-null value (Cypher's max)."""
    return Aggregate("max", argument)


def avg(argument: Expr) -> Aggregate:
    """Mean of the non-null values, as a float; None when there are none."""
    return Aggregate("avg", argument)


class OrderKey:
    """Sort key built by +expr (ascending) or -expr (descending).

    The sign may also sit on the first node alone: ``(+x)['age']`` is ``+x['age']``, and
    ``(+x)['R'](y)`` is the optional match ``+x['R'](y)``.
    """

    def __init__(self, expr: Expr, descending: bool) -> None:
        self.expr = expr.inner if isinstance(expr, Distinct) else expr
        self.descending = descending

    def _signed(self, value: Any) -> Any:
        return -value if self.descending else +value

    def __getitem__(self, item: object) -> Any:
        return self._signed(self.expr[item])  # type: ignore[index]

    def __call__(self, *items: object) -> Any:
        return self._signed(self.expr(*items))  # type: ignore[operator]

    __iter__ = None  # Otherwise __getitem__ would make it iterable.

    def __repr__(self) -> str:
        return f"{'-' if self.descending else '+'}{self.expr!r}"


# --- Conditions ---------------------------------------------------------------------------


def _is_pattern(value: object) -> bool:
    """Whether value is a Pattern, without importing pattern.py at module level."""
    from .pattern import Pattern
    return isinstance(value, Pattern)


def require_condition(value: object) -> Condition:
    """Return value if it is a condition, or raise a TypeError that says how to write one."""
    if isinstance(value, Condition):
        return value
    raise TypeError(
        f"expected a FIRE condition, got {value!r}. A Pod needs a subject, e.g. x['age'] == (_ > 5).")


class Condition(Logex):
    """A Logex over variable bindings, with three-valued truth."""

    def truth(self, env: Bindings) -> bool | None:
        """True, False, or None when unknown."""
        raise NotImplementedError

    def __call__(self, env: object) -> bool:
        return self.truth(cast(Bindings, env)) is True

    def __and__(self, other: object) -> AllOf:
        if _is_pattern(other):
            return NotImplemented
        return AllOf(self, require_condition(other))

    def __or__(self, other: object) -> AnyOf:
        return AnyOf(self, require_condition(other))

    def __invert__(self) -> Negation:
        return Negation(self)

    def __bool__(self) -> NoReturn:
        raise TypeError(
            "a condition has no truth value yet. Use & | ~ instead of and/or/not, "
            "and do not chain comparisons.")

    def copy(self) -> Logex:
        return copy.copy(self)


class AllOf(Condition, And):
    """Three-valued AND of two conditions."""

    _left: Condition
    _right: Condition

    def truth(self, env: Bindings) -> bool | None:
        left = self._left.truth(env)
        if left is False:
            return False
        right = self._right.truth(env)
        if right is False:
            return False
        return None if left is None or right is None else True


class AnyOf(Condition, Or):
    """Three-valued OR of two conditions."""

    _left: Condition
    _right: Condition

    def truth(self, env: Bindings) -> bool | None:
        left = self._left.truth(env)
        if left is True:
            return True
        right = self._right.truth(env)
        if right is True:
            return True
        return None if left is None or right is None else False


class Negation(Condition, Not):
    """Three-valued NOT of a condition."""

    _inner: Condition

    def truth(self, env: Bindings) -> bool | None:
        inner = self._inner.truth(env)
        return None if inner is None else not inner


class Comparison(Condition):
    """Atomic comparison between an expression and a value or expression."""

    def __init__(self, left: Expr, op: str, right: object) -> None:
        self.left, self.op, self.right = left, op, right

    def truth(self, env: Bindings) -> bool | None:
        left, right = value_of(self.left, env), value_of(self.right, env)
        if self.op in _ORDERINGS:
            return values.ordered(_ORDERINGS[self.op], left, right)
        same = values.equals(left, right)
        if same is None or self.op == "==":
            return same
        return not same

    def __repr__(self) -> str:
        return f"({self.left!r} {self.op} {self.right!r})"


class IsBound(Condition):
    """``x == None`` / ``x != None`` / ``x == o``. Never unknown."""

    def __init__(self, expr: Expr, negated: bool) -> None:
        self.expr, self.negated = expr, negated

    def truth(self, env: Bindings) -> bool:
        return (self.expr.evaluate(env) is not None) != self.negated

    def __repr__(self) -> str:
        return f"({self.expr!r} {'==' if self.negated else '!='} None)"


class Membership(Condition):
    """``x == {a, b}``: x is one of the values."""

    def __init__(self, expr: Expr, options: tuple[object, ...], negated: bool) -> None:
        options = tuple(values.plain(option) for option in options)
        for option in options:
            if not isinstance(option, SCALAR_TYPES):
                raise TypeError(f"membership options must be scalar values, got {option!r}")
        self.expr, self.options, self.negated = expr, options, negated

    def truth(self, env: Bindings) -> bool | None:
        value = self.expr.evaluate(env)
        if value is None:
            return None
        return any(values.equals(value, option) for option in self.options) != self.negated

    def __repr__(self) -> str:
        return f"({self.expr!r} {'not in' if self.negated else 'in'} {self.options!r})"


class Opaque(Condition):
    """An arbitrary Pod applied to a value."""

    def __init__(self, predicate: Logex, expr: Expr) -> None:
        self.predicate, self.expr = predicate, expr

    def truth(self, env: Bindings) -> bool | None:
        value = self.expr.evaluate(env)
        return None if value is None else bool(self.predicate(value))

    def __repr__(self) -> str:
        return f"{self.predicate!r}({self.expr!r})"


class Exists(Condition):
    """True when the sub-pattern has at least one match given the outer bindings."""

    def __init__(self, pattern: Pattern) -> None:
        pattern.require_plain("used as a condition")
        self.pattern = pattern

    def truth(self, env: Bindings) -> bool:
        from .match import Env, match_scope
        # Conditions only run inside the matcher, which always passes an Env.
        scope = cast(Env, env)
        return next(match_scope(self.pattern, scope, self.pattern.is_simple), None) is not None

    def __repr__(self) -> str:
        return f"exists({self.pattern!r})"


def compare(left: Expr, op: str, right: object) -> Condition:
    """Lower a Python comparison on an expression into a condition.

    Each kind of right side (None or o, a Pod, a set, a variable, a value) becomes its own
    condition class; anything ambiguous raises a TypeError that says what to write instead.
    """
    from .pattern import Label

    right = values.plain(right)
    if isinstance(left, (Aggregate, Distinct)):
        raise TypeError(f"{left!r} cannot be used in a condition (filtering on aggregates is not supported)")
    equality = op in ("==", "!=")
    if isinstance(right, Label):
        raise TypeError(ALIAS_HINT)
    if right is None or isinstance(right, Oh):
        if not equality or isinstance(left, Arithmetic):
            raise TypeError("only a variable or a property can be tested with == / != None or o")
        # `== o` means "is bound"; `== None` means "is not bound".
        return IsBound(left, negated=(op == "==") == (right is None))
    if isinstance(right, Condition):
        raise TypeError("cannot compare an expression with a condition")
    if isinstance(right, Logex):
        if not equality:
            raise TypeError("apply a Pod with == or !=, e.g. x['age'] == (_ >= 18)")
        applied = apply_predicate(right, left)
        return applied if op == "==" else Negation(applied)
    if isinstance(right, (set, frozenset)):
        if not equality or not isinstance(left, PropertyRef):
            raise TypeError("membership is written property == {a, b}")
        return Membership(left, tuple(right), negated=op == "!=")
    if isinstance(right, (Aggregate, Distinct)):
        raise TypeError(f"{right!r} cannot be used in a condition")
    if isinstance(left, Variable) or isinstance(right, Variable):
        if not (isinstance(left, Variable) and isinstance(right, Variable) and equality):
            raise TypeError("a variable can only be compared with another variable, using == or !=")
    elif not isinstance(right, (Expr, *SCALAR_TYPES)):
        raise TypeError(f"unsupported comparison value: {right!r}")
    return Comparison(left, op, right)


def apply_predicate(predicate: Logex, expr: Expr) -> Condition:
    """Apply a Pod, or a tree of Pods, to an expression."""
    if isinstance(predicate, Condition):
        raise TypeError(f"{predicate!r} is already a condition; combine it with & or |")
    if isinstance(predicate, NomPod):
        return compare(expr, predicate.op, predicate.operand)
    if isinstance(predicate, And):
        return AllOf(apply_predicate(predicate._left, expr), apply_predicate(predicate._right, expr))
    if isinstance(predicate, Or):
        return AnyOf(apply_predicate(predicate._left, expr), apply_predicate(predicate._right, expr))
    if isinstance(predicate, Not):
        return Negation(apply_predicate(predicate._inner, expr))
    return Opaque(predicate, expr)


def matches(pattern: Agex, *expressions: Expr) -> Condition:
    """Match a fixed-width Agex against expressions, position by position.

    ``matches(Agex([o, 'Bob', _ > 3]), a['name'], b['name'], c['age'])``
    """
    if not isinstance(pattern, Agex):
        raise TypeError("matches() takes an Agex as its first argument")
    items = list(pattern.obj)
    if any(item is ... for item in items):
        raise ValueError("`...` is not supported here: a row of expressions has a fixed width")
    if len(items) != len(expressions) or not items:
        raise ValueError(f"the Agex has {len(items)} positions but {len(expressions)} expressions were given")
    result: Condition | None = None
    for item, expr in zip(items, expressions):
        condition = compare(expr, "==", item)
        result = condition if result is None else AllOf(result, condition)
    assert result is not None  # items is not empty
    return result
