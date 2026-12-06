import pytest

from volve import Logex, Nom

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
