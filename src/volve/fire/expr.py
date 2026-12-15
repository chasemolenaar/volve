"""Value expressions and conditions.

Nothing here runs when it is written: `user['name'] == 'Alice'` builds a `Comparison`, which is a
`Logex` evaluated later against variable bindings.

Conditions use three-valued logic: `truth()` returns True, False or None (unknown). Calling a
condition returns True only when its truth is True.
"""

from __future__ import annotations

import copy
from collections.abc import Callable, Mapping
from functools import reduce
from typing import TYPE_CHECKING, Any, NoReturn, TypeAlias, cast

from ..air.agex import Agex
from ..air.logex import And, Logex, Not, Or
from ..air.nom import Nom, NomPod
from ..air.oh import Oh
from . import values
from .graph import Edge, Node
from .helpers import empty, is_in
from .values import OPERATORS, Scalar

if TYPE_CHECKING:
    from .pattern import Pattern

Bindings: TypeAlias = Mapping["Variable", Node | Edge | None]
"""What a variable is bound to: a node, an edge, or None when an optional part found nothing."""

ALIAS_HINT = (
    "a bare label is not a variable. `(a:=User)` and `(b:=User)` bind the same object to both "
    "names; call the label to get distinct variables: `(a:=User())`."
)
NO_TRUTH_HINT = (
    "a query expression has no truth value yet. Use & | ~ instead of and/or/not, "
    "and write `(x >= 1) & (x < 5)` instead of `1 <= x < 5`."
)
NO_ITER_HINT = (
    "a query expression cannot be unpacked or iterated: that would happen before the "
    "query runs. Use collect(x) instead of {*x}."
)


# Operator dunders that build expressions instead of computing (see Expr):
#   x['age'] < 30  -> compare(x['age'], "<", 30)
#   x['a'] * 2     -> Arithmetic("*", x['a'], 2)
#   2 * x['a']     -> Arithmetic("*", 2, x['a'])
Dunder: TypeAlias = Callable[["Expr", object], Any]

def _compares(op: str) -> Dunder:            return lambda self, other: compare(self, op, other)
def _computes(op: str) -> Dunder:            return lambda self, other: Arithmetic(op, self, other)
def _computes_reflected(op: str) -> Dunder:  return lambda self, other: Arithmetic(op, other, self)


class Expr:
    """Something that has a value once variables are bound.

        evaluate(env)  the value under these bindings; None when it is unknown
        key()          structural identity: two references to the same property have the same key
        variables()    the variables this expression reads

    Operators build instead of computing: a comparison gives a `Condition`, `+ - * /` give
    `Arithmetic`, and a sign gives a sort key (`-x['age']` sorts descending, as in docs/ideas.py).
    `and`, `or`, `not`, chained comparisons and unpacking raise, because they would run now.
    """

    __hash__ = object.__hash__

    def evaluate(self, env: Bindings) -> object:  raise NotImplementedError
    def key(self) -> tuple[object, ...]:          raise NotImplementedError
    def variables(self) -> set[Variable]:         raise NotImplementedError

    # Compare when comparison operator (==, !=, <, <=, >, >=)
    __eq__       = _compares("==")
    __ne__       = _compares("!=")
    __lt__       = _compares("<")
    __le__       = _compares("<=")
    __gt__       = _compares(">")
    __ge__       = _compares(">=")

    # Arithmetic operator (+, -, *, /), with the reflected forms for `1 + x['a']`
    __add__      = _computes("+")
    __sub__      = _computes("-")
    __mul__      = _computes("*")
    __truediv__  = _computes("/")
    __radd__     = _computes_reflected("+")
    __rsub__     = _computes_reflected("-")
    __rmul__     = _computes_reflected("*")
    __rtruediv__ = _computes_reflected("/")

    # Sort order when selected: +x['age'] ascending, -x['age'] descending
    def __pos__(self) -> OrderKey:  return OrderKey(self, descending=False)
    def __neg__(self) -> OrderKey:  return OrderKey(self, descending=True)

    # Would run before the query does
    def __bool__(self) -> NoReturn: raise TypeError(NO_TRUTH_HINT)
    def __iter__(self) -> NoReturn: raise TypeError(NO_ITER_HINT)


class Variable(Expr):
    """A pattern variable, bound to a node or an edge. Its identity is the Python object.

    Its value is whatever it is bound to, its key is its identity, and it reads only itself.
    """
    def evaluate(self, env: Bindings) -> object: return env.get(self)
    def key(self) -> tuple[object, ...]:         return ("variable", id(self))
    def variables(self) -> set[Variable]:        return {self}


class PropertyRef(Expr):
    """`x['name']`: a property of a bound node or edge; None when `x` is unbound or lacks it.

    Calling it means something else: `x['R'](y)` is an undirected hop, and `x['name'](_)` is DISTINCT.
    """
    def __init__(self, variable: Variable, name: str) -> None: self.variable, self.name = variable, name

    def key(self) -> tuple[object, ...]:  return ("property", id(self.variable), self.name)
    def variables(self) -> set[Variable]: return {self.variable}
    def __repr__(self) -> str:            return f"{self.variable!r}[{self.name!r}]"

    def __getitem__(self, item: object) -> NoReturn:
        raise TypeError("nested properties are not supported; to follow a relationship, call it: x['R'](y)")

    def evaluate(self, env: Bindings) -> object:
        element = env.get(self.variable)
        if (element is None): return None
        else:                 return element.properties.get(self.name)

    def __call__(self, target: object = None) -> Distinct | Pattern:
        from .pattern import hop_from
        match target:
            case Nom(): return Distinct(self)
            case _:     return hop_from(self.variable, self.name, "any", target)


# _operand(x['price']) -> x['price'], _operand(np.int64(2)) -> 2, _operand(count(x)) -> TypeError
def _operand(value: object) -> object:
    """Check one side of an arithmetic expression: a property, arithmetic, or a scalar."""
    value = values.plain(value)
    match value:
        case Aggregate() | Distinct() | Variable(): raise TypeError(f"{value!r} cannot be used in arithmetic")
        case Expr() | Scalar():                     return value
        case _:                                     raise TypeError(f"unsupported operand: {value!r}")


# value_of(x['age'], env) -> 30, value_of(5, env) -> 5
def value_of(operand: object, env: Bindings) -> object:
    """Evaluate an operand, which is an expression or a constant."""
    match operand:
        case Expr(): return operand.evaluate(env)
        case _:      return operand


# key_of(x['age']) -> ("property", ...), key_of(5) -> ("constant", ("number", 5))
def key_of(operand: object) -> tuple[object, ...]:
    """Structural identity of an operand, which is an expression or a constant."""
    match operand:
        case Expr(): return operand.key()
        case _:      return ("constant", values.distinct_key(operand))


class Arithmetic(Expr):
    """`left op right` over properties and constants, such as `x['price'] * x['quantity']`.

    Each side is checked when built; evaluating gives None when either side is unknown or not a
    number, or on division by zero (see values.arithmetic).
    """
    def __init__(self, op: str, left: object, right: object) -> None:
        self.op, self.left, self.right = op, _operand(left), _operand(right)

    def evaluate(self, env: Bindings) -> object:
        return values.arithmetic(self.op, value_of(self.left, env), value_of(self.right, env))

    def key(self) -> tuple[object, ...]: return ("arithmetic", self.op, key_of(self.left), key_of(self.right))
    def __repr__(self) -> str:           return f"({self.left!r} {self.op} {self.right!r})"

    # (x['a'] + y['b']).variables() -> {x, y}; a constant side reads no variables
    def variables(self) -> set[Variable]:
        sides = [side for side in [self.left, self.right] if isinstance(side, Expr)]
        return set().union(*(side.variables() for side in sides))


class Distinct(Expr):
    """`x(_)`: the sketches' spelling of DISTINCT. It has the value, key and variables of `inner`."""
    def __init__(self, inner: Expr) -> None: self.inner = inner

    def evaluate(self, env: Bindings) -> object: return self.inner.evaluate(env)
    def key(self) -> tuple[object, ...]:         return self.inner.key()
    def variables(self) -> set[Variable]:        return self.inner.variables()
    def __repr__(self) -> str:                   return f"{self.inner!r}(_)"


class Aggregate(Expr):
    """A value computed over a group of matches, such as `count(x)`. project.py computes it.

    `function` is Cypher's name (sum, min, max); `spelling` is the Python one (total, least,
    greatest), used in messages. It cannot be evaluated per match, nor nested.
    """

    argument: Expr | None

    # The functions whose Python name differs from Cypher's
    _SPELLINGS = {"sum": "total", "min": "least", "max": "greatest"}

    # Aggregate("count", x(_)) -> count(DISTINCT x), Aggregate("count", count(x)) -> TypeError
    def __init__(self, function: str, argument: Expr | None, distinct: bool = False) -> None:
        self.function = function
        match argument:
            case Aggregate():   raise TypeError(self._usage(argument))
            case Distinct():    self.argument, self.distinct = argument.inner, True
            case Expr() | None: self.argument, self.distinct = argument, distinct
            case _:             raise TypeError(self._usage(argument))

    @property
    def spelling(self) -> str: return self._SPELLINGS.get(self.function, self.function)

    def _usage(self, argument: object) -> str:
        return f"{self.spelling}() takes a variable, property or arithmetic expression, got {argument!r}"

    def evaluate(self, env: Bindings) -> NoReturn:
        raise TypeError(f"{self.spelling}() can only be selected or ordered by, not evaluated per match")

    def key(self) -> tuple[object, ...]:
        match self.argument:
            case None: return ("aggregate", self.function, None, self.distinct)
            case _:    return ("aggregate", self.function, self.argument.key(), self.distinct)

    def variables(self) -> set[Variable]:
        match self.argument:
            case None: return set()
            case _:    return self.argument.variables()

    def __repr__(self) -> str:
        match self.argument:
            case None: return f"{self.spelling}(*)"
            case _:    return f"{self.spelling}({self.argument!r})"


# Aggregates, named as in Python where Cypher's names are taken by built-ins (sum, min, max):
#   count()      the number of matches; count(x) the number of non-null values
#   collect(x)   the non-null values as a list
#   total(x)     sum of the non-null values (Cypher's sum); 0 when there are none
#   least(x)     smallest non-null value (Cypher's min)
#   greatest(x)  largest non-null value (Cypher's max)
#   avg(x)       mean of the non-null values, as a float; None when there are none
def count(argument: Expr | None = None) -> Aggregate: return Aggregate("count", argument)
def collect(argument: Expr) -> Aggregate:             return Aggregate("collect", argument)
def total(argument: Expr) -> Aggregate:               return Aggregate("sum", argument)
def least(argument: Expr) -> Aggregate:               return Aggregate("min", argument)
def greatest(argument: Expr) -> Aggregate:            return Aggregate("max", argument)
def avg(argument: Expr) -> Aggregate:                 return Aggregate("avg", argument)


class OrderKey:
    """A sort key built by `+expr` (ascending) or `-expr` (descending).

    The sign may also sit on the first node alone, and moves onto what follows:
    `(+x)['age']` is `+x['age']`, and `(+x)['R'](y)` is the optional match `+x['R'](y)`.
    """

    __iter__ = None  # otherwise __getitem__ would make it iterable

    def __init__(self, expr: Expr, descending: bool) -> None:
        self.descending = descending
        match expr:
            case Distinct(): self.expr = expr.inner
            case _:          self.expr = expr

    def __getitem__(self, item: object) -> Any:   return self._signed(self.expr[item])  # type: ignore[index]
    def __call__(self, *items: object) -> Any:    return self._signed(self.expr(*items))  # type: ignore[operator]

    def _signed(self, value: Any) -> Any:
        if (self.descending): return -value
        else:                 return +value

    def __repr__(self) -> str:
        if (self.descending): return f"-{self.expr!r}"
        else:                 return f"+{self.expr!r}"


# --- Conditions ---------------------------------------------------------------------------


# _is_pattern(x['R'](y)) -> True; checked without importing pattern.py at module level
def _is_pattern(value: object) -> bool:
    from .pattern import Pattern
    return isinstance(value, Pattern)


# require_condition(x['age'] > 5) -> the condition, require_condition(_ > 5) -> TypeError
def require_condition(value: object) -> Condition:
    """Return `value` if it is a condition, or raise a TypeError that says how to write one."""
    match value:
        case Condition(): return value
        case _: raise TypeError(f"expected a FIRE condition, got {value!r}. "
                                "A Pod needs a subject, e.g. x['age'] == (_ > 5).")


class Condition(Logex):
    """A Logex over variable bindings, with three-valued truth.

        truth(env)  True, False, or None when unknown
        cond(env)   True only when the truth is True
        & | ~       combine conditions (and/or/not raise, because they would run now)
    """
    def truth(self, env: Bindings) -> bool | None: raise NotImplementedError
    def __call__(self, env: object) -> bool:       return self.truth(cast(Bindings, env)) is True
    def __or__(self, other: object) -> AnyOf:      return AnyOf(self, require_condition(other))
    def __invert__(self) -> Negation:              return Negation(self)
    def copy(self) -> Logex:                       return copy.copy(self)

    def __bool__(self) -> NoReturn:
        raise TypeError("a condition has no truth value yet. Use & | ~ instead of and/or/not, "
                        "and do not chain comparisons.")

    # condition & pattern is left to Pattern.__rand__, which adds the condition to the pattern
    def __and__(self, other: object) -> AllOf:
        if (_is_pattern(other)): return NotImplemented
        else:                    return AllOf(self, require_condition(other))


class AllOf(Condition, And):
    """Three-valued AND of two conditions. The right side is skipped once the left is False."""

    _left: Condition
    _right: Condition

    def truth(self, env: Bindings) -> bool | None:
        left = self._left.truth(env)
        if (left is False): return False                        # False & A === False
        match (left, self._right.truth(env)):
            case (_, False):              return False          # A & False === False
            case (None, _) | (_, None):   return None           # None & A === None
            case _:                       return True           # True & True === True


class AnyOf(Condition, Or):
    """Three-valued OR of two conditions. The right side is skipped once the left is True."""

    _left: Condition
    _right: Condition

    def truth(self, env: Bindings) -> bool | None:
        left = self._left.truth(env)
        if (left is True): return True                          # True | A === True
        match (left, self._right.truth(env)):
            case (_, True):               return True           # A | True === True
            case (None, _) | (_, None):   return None           # None | A === None
            case _:                       return False          # False | False === False


class Negation(Condition, Not):
    """Three-valued NOT of a condition: the negation of unknown is unknown."""

    _inner: Condition

    def truth(self, env: Bindings) -> bool | None: return values.negate(self._inner.truth(env))


class Comparison(Condition):
    """`left op right`, such as `x['age'] > 30` or `x == y`, where `left` is an expression."""
    def __init__(self, left: Expr, op: str, right: object) -> None: self.left, self.op, self.right = left, op, right
    def __repr__(self) -> str:                                      return f"({self.left!r} {self.op} {self.right!r})"

    def truth(self, env: Bindings) -> bool | None:
        left, right = value_of(self.left, env), value_of(self.right, env)
        match self.op:
            case "==": return values.equals(left, right)
            case "!=": return values.negate(values.equals(left, right))
            case _:    return values.ordered(OPERATORS[self.op], left, right)


class IsBound(Condition):
    """`x != None` or `x == o`: whether `x` has a value. `negated` flips it (`x == None`). Never unknown."""
    def __init__(self, expr: Expr, negated: bool) -> None: self.expr, self.negated = expr, negated
    def truth(self, env: Bindings) -> bool:                return (self.expr.evaluate(env) is not None) != self.negated

    def __repr__(self) -> str:
        if (self.negated): return f"({self.expr!r} == None)"
        else:              return f"({self.expr!r} != None)"


class Membership(Condition):
    """`x['color'] == {'red', 'blue'}`: the value is one of the options. `negated` gives `!=`."""

    def __init__(self, expr: Expr, options: tuple[object, ...], negated: bool) -> None:
        options = tuple(values.plain(option) for option in options)
        if any((bad := option) not in Scalar for option in options):
            raise TypeError(f"membership options must be scalar values, got {bad!r}")
        self.expr, self.options, self.negated = expr, options, negated

    def truth(self, env: Bindings) -> bool | None:
        value = self.expr.evaluate(env)
        if (value is None): return None
        found = any(values.equals(value, option) for option in self.options)
        return found != self.negated

    def __repr__(self) -> str:
        if (self.negated): return f"({self.expr!r} not in {self.options!r})"
        else:              return f"({self.expr!r} in {self.options!r})"


class Opaque(Condition):
    """A Pod that FIRE cannot read, run as a black box on each match.

    `compare` turns the Pods it understands into conditions it can inspect: `_ > 5` becomes a
    `Comparison`, and `&`, `|`, `~` of those become `AllOf`, `AnyOf`, `Negation`. Any other Pod,
    such as `x['name'] == Pod(lambda name: name.startswith('A'), "starts with A")`, lands here:
    on each match FIRE evaluates `expr`, then calls the Pod with that value. FIRE cannot see
    inside it, so it is unknown on a null and cannot be translated for a database backend.
    """
    def __init__(self, predicate: Logex, expr: Expr) -> None: self.predicate, self.expr = predicate, expr
    def __repr__(self) -> str:                                return f"{self.predicate!r}({self.expr!r})"

    def truth(self, env: Bindings) -> bool | None:
        value = self.expr.evaluate(env)
        if (value is None): return None
        else:               return bool(self.predicate(value))


class Exists(Condition):
    """True when the sub-pattern has at least one match, given the outer bindings."""

    def __init__(self, pattern: Pattern) -> None:
        pattern.require_plain("used as a condition")
        self.pattern = pattern

    def __repr__(self) -> str: return f"exists({self.pattern!r})"

    # Conditions only run inside the matcher, which always passes an Env
    def truth(self, env: Bindings) -> bool:
        from .match import Env, match_scope
        found = match_scope(self.pattern, cast(Env, env), self.pattern.is_simple)
        return next(found, None) is not None


# compare(x['age'], ">", 30) -> Comparison, compare(x['age'], "==", _ > 5) -> Comparison via the Pod
# compare(x['nick'], "==", None) -> IsBound, compare(x['color'], "==", {"red"}) -> Membership
def compare(left: Expr, op: str, right: object) -> Condition:
    """Lower a Python comparison on an expression into a condition.

    Each kind of right side (None or o, a Pod, a set, a variable, a value) becomes its own
    condition class; anything ambiguous raises a TypeError that says what to write instead.
    """
    from .pattern import Label

    right    = values.plain(right)
    equality = (op in ["==", "!="])
    negated  = (op == "!=")

    match (left, right):
        # Aggregates are computed after matching, so they cannot filter matches
        case (Aggregate() | Distinct(), _):
            raise TypeError(f"{left!r} cannot be used in a condition (filtering on aggregates is not supported)")
        case (_, Aggregate() | Distinct()):
            raise TypeError(f"{right!r} cannot be used in a condition")
        case (_, Label()):
            raise TypeError(ALIAS_HINT)

        # `== o` means "is bound", `== None` means "is not bound"
        case (_, None | Oh()) if (not equality or isinstance(left, Arithmetic)):
            raise TypeError("only a variable or a property can be tested with == / != None or o")
        case (_, None | Oh()):
            return IsBound(left, negated=(op == "==") == (right is None))

        # A Pod is applied to the left side: x['age'] == (_ > 5)
        case (_, Condition()):
            raise TypeError("cannot compare an expression with a condition")
        case (_, Logex()) if not equality:
            raise TypeError("apply a Pod with == or !=, e.g. x['age'] == (_ >= 18)")
        case (_, Logex()) if negated:
            return Negation(apply_predicate(right, left))
        case (_, Logex()):
            return apply_predicate(right, left)

        # A set of options: x['color'] == {'red', 'blue'}
        case (PropertyRef(), set() | frozenset()) if equality:
            return Membership(left, tuple(right), negated)
        case (_, set() | frozenset()):
            raise TypeError("membership is written property == {a, b}")

        # Variables compare by identity of what they are bound to
        case (Variable(), Variable()) if equality:
            return Comparison(left, op, right)
        case (Variable(), _) | (_, Variable()):
            raise TypeError("a variable can only be compared with another variable, using == or !=")

        case (_, Expr() | Scalar()):
            return Comparison(left, op, right)
        case _:
            raise TypeError(f"unsupported comparison value: {right!r}")


# apply_predicate((_ > 5) & (_ < 9), x['age']) -> AllOf(x['age'] > 5, x['age'] < 9)
def apply_predicate(predicate: Logex, expr: Expr) -> Condition:
    """Apply a Pod, or a tree of Pods, to an expression."""
    match predicate:
        case Condition(): raise TypeError(f"{predicate!r} is already a condition; combine it with & or |")
        case NomPod():    return compare(expr, predicate.op, predicate.operand)
        case And():       return AllOf(apply_predicate(predicate._left, expr), apply_predicate(predicate._right, expr))
        case Or():        return AnyOf(apply_predicate(predicate._left, expr), apply_predicate(predicate._right, expr))
        case Not():       return Negation(apply_predicate(predicate._inner, expr))
        case _:           return Opaque(predicate, expr)


# matches(Agex([o, 'Bob', _ > 3]), a['name'], b['name'], c['age'])
#   -> (a['name'] == o) & (b['name'] == 'Bob') & (c['age'] == (_ > 3))
def matches(pattern: Agex, *expressions: Expr) -> Condition:
    """Match a fixed-width Agex against expressions, position by position."""
    match pattern:
        case Agex(): items = list(pattern.obj)
        case _:      raise TypeError("matches() takes an Agex as its first argument")

    if is_in(..., items):
        raise ValueError("`...` is not supported here: a row of expressions has a fixed width")
    if (empty(items) or len(items) != len(expressions)):
        raise ValueError(f"the Agex has {len(items)} positions but {len(expressions)} expressions were given")

    conditions = [compare(expr, "==", item) for item, expr in zip(items, expressions)]
    return reduce(AllOf, conditions)
