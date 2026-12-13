import pytest

from volve import Logex, Nom, Pod
from volve.air.logex import And, Not
from volve.air.nom import NomPod

_ = Nom()


@pytest.mark.parametrize(
    "pattern, value, expected",
    [
        (_ < 5, 4, True),
        (_ < 5, 5, False),
        (_ <= 5, 5, True),
        (_ > 5, 6, True),
        (_ > 5, 5, False),
        (_ >= 5, 5, True),
        (_ == 5, 5, True),
        (_ == 5, 6, False),
        (_ != 5, 6, True),
        (_ != 5, 5, False),
    ],
)
def test_comparisons(pattern, value, expected):
    assert isinstance(pattern, Logex)
    assert (value == pattern) is expected
    assert (pattern == value) is expected
    assert (value != pattern) is (not expected)


@pytest.mark.parametrize("value, a, b", [(1, True, False), (5, True, True), (20, False, True), (-1, False, False)])
def test_junctions(value, a, b):
    A, B = (_ >= 0) & (_ <= 10), (_ >= 3)
    assert (value == (A & B)) is (a and b)
    assert (value == (A | B)) is (a or b)
    assert (value == (A ^ B)) is (a != b)
    assert (value == ~A) is (not a)


def test_chained_comparison_raises_instead_of_dropping_condition():
    with pytest.raises(TypeError, match="ambiguous"):
        5 == (18 < _ < 65)


def test_explicit_range_works():
    adult = (18 <= _) & (_ < 65)
    assert 30 == adult
    assert not (5 == adult)
    assert not (70 == adult)


def test_logex_refuses_bool():
    with pytest.raises(TypeError):
        bool(_ > 100)
    with pytest.raises(TypeError):
        (_ > 1) and (_ < 3)


def test_repr_shows_grouping():
    assert repr(((_ < 0) | (_ > 10)) & (_ < 100)) == "(((_ < 0) | (_ > 10)) & (_ < 100))"
    assert repr(~(_ == 1)) == "~(_ == 1)"


def test_incomparable_value_does_not_match():
    assert not ("a" == (_ < 5))
    assert "a" == ~(_ < 5)


def test_decimal_nan_does_not_match():
    from decimal import Decimal

    # Ordering a Decimal NaN raises InvalidOperation; like 'a' < 5 it is no match
    nan = Decimal("NaN")
    for pattern in (_ < 1, _ <= 1, _ > 1, _ >= 1, _ == 1):
        assert not (nan == pattern)
    assert nan == (_ != 1)
    assert nan == ~(_ < 1)
    assert Decimal("2.5") == (_ > 1)  # ordinary Decimals still compare


def test_errors_other_than_incomparable_still_propagate_from_noms():
    class Exploding:
        def __lt__(self, other):
            raise ZeroDivisionError("boom")

    with pytest.raises(ZeroDivisionError):
        Exploding() == (_ < 1)


def test_membership_and_hashing():
    assert 5 in [_ > 3]
    assert 1 not in [_ > 3]
    pattern = _ > 3
    assert {pattern: "x"}[pattern] == "x"
    assert hash(_) is not None


def test_copy_is_independent_and_equivalent():
    pattern = (_ > 0) & ~(_ == 3)
    clone = pattern.copy()
    assert clone is not pattern
    assert [v == clone for v in range(-1, 5)] == [v == pattern for v in range(-1, 5)]


@pytest.mark.parametrize("operand", [5, True, "x", None, [1]])
def test_non_logex_operand_raises_when_built(operand):
    with pytest.raises(TypeError, match="unsupported operand"):
        (_ > 1) & operand
    with pytest.raises(TypeError, match="unsupported operand"):
        operand | (_ > 1)
    with pytest.raises(TypeError, match="unsupported operand"):
        (_ > 1) ^ operand


def test_chains_are_flattened():
    chain = (_ > 0) & (_ < 10) & (_ != 5)
    assert repr(chain) == "((_ > 0) & (_ < 10) & (_ != 5))"
    mixed = ((_ < 0) | (_ > 10)) & (_ != 20)
    assert repr(mixed) == "(((_ < 0) | (_ > 10)) & (_ != 20))"


def test_long_chains_do_not_hit_recursion_limit():
    import functools

    every = functools.reduce(lambda a, b: a & b, [(_ > -i) for i in range(5000)])
    some = functools.reduce(lambda a, b: a | b, [(_ == i) for i in range(5000)])
    assert 1 == every and not (-1 == every)
    assert 4999 == some and not (5000 == some)
    assert repr(every).count("&") == 4999


@pytest.mark.parametrize("value, expected", [(0, False), (1, True), (2, False), (3, True)])
def test_xor_is_parity(value, expected):
    # a ^ b ^ c is true when an odd number of parts match
    pattern = (_ >= 1) ^ (_ >= 2) ^ (_ >= 3)
    assert (value == pattern) is expected


def test_errors_in_custom_pod_closures_stay_visible():
    from volve import Pod

    broken = Pod(lambda v: v + "x", "broken")
    with pytest.raises(TypeError):
        1 == broken
    # Built-in comparisons still treat incomparable values as no match
    assert not ("a" == (_ < 5))


# --- deep mixed trees, ~~ and FIRE's binary view ---------------------------

def test_deeply_nested_mixed_junctions_dont_recurse():
    p = _ > 0
    for i in range(5000):
        p = (p & (_ > -i)) if i % 2 else (p | (_ < -10**9))
    assert 5 == p and not (-5 == p)
    assert repr(p).startswith("((((")


def test_many_stacked_nots():
    p = _ > 0
    for _i in range(5001):
        p = Not(p)  # built directly, as ~ would cancel them out
    assert -1 == p and not (1 == p)
    assert repr(p).count("~") == 5001


def test_double_negation_cancels():
    p = _ > 0
    assert ~~p is p


def test_xor_and_short_circuit_through_the_walker():
    calls = []
    spy = Pod(lambda v: calls.append(v) or True, "spy")
    assert 1 == ((_ < 5) | spy) and calls == []
    assert not (9 == ((_ < 5) & spy)) and calls == []
    assert 1 == ((_ > 0) ^ (_ > 5) ^ (_ > 10))
    assert not (7 == ((_ > 0) ^ (_ > 5) ^ (_ > 10)))


def test_binary_view_of_junctions():
    a, b, c = _ > 1, _ > 2, _ > 3
    j = a & b & c
    assert j._left is a and isinstance(j._right, And) and j._right._parts == (b, c)
    assert (a | b)._right is b


def test_nom_builds_nompods_with_op_and_operand():
    for pod, op in [(_ < 5, "<"), (_ <= 5, "<="), (_ > 5, ">"), (_ >= 5, ">="),
                    (_ == 5, "=="), (_ != 5, "!=")]:
        assert isinstance(pod, NomPod) and (pod.op, pod.operand) == (op, 5)
        copy = pod.copy()
        assert (copy.op, copy.operand) == (op, 5) and copy(5) == pod(5)
