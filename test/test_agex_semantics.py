"""Agex semantics: o, ..., nesting, AgexResult, and the placement of `...`.

The placement tests check the DP against a brute-force search.
"""
import itertools
import random
import time

import pytest

from volve import Agex, AgexResult, Nom, o

_ = Nom()
T, F = True, False


# --- o ---------------------------------------------------------------------

def test_oh_matches_non_none():
    assert o == 1
    assert o == []
    assert not (o == None)  # noqa: E711
    assert o != None  # noqa: E711 - Oh.__ne__ is the inverse of __eq__
    assert not (o != 0)


def test_oh_is_hashable():
    assert {o: 1}[o] == 1


def test_oh_placeholders_raise_clearly():
    with pytest.raises(NotImplementedError, match="Agex"):
        o[1]
    with pytest.raises(TypeError, match=r"\.\.\."):
        [*o]


# --- element-wise matching ---------------------------------------------------

def test_elementwise_without_wildcards():
    assert (Agex([1, 2, 3]) == [1, 2, 3])() == [T, T, T]
    assert (Agex([1, o, 3]) == [1, None, 4])() == [T, F, F]
    assert (Agex([_ > 0, _ < 0]) == [1, 1])() == [T, F]


def test_result_type_is_consistent():
    assert isinstance(Agex([1]) == [1], AgexResult)
    assert isinstance(Agex([1]) == Agex([1]), AgexResult)
    assert isinstance(Agex([1]) == [1, 2], AgexResult)
    assert isinstance(Agex([1]), Agex) and isinstance(Agex([1]) == [1], Agex)


def test_ne_negates_elementwise():
    assert (Agex([1, 2]) != [1, 3])() == [F, T]
    assert bool(Agex([1, 2]) != [1, 2, 3])  # doesn't fit -> every item mismatches


def test_o_and_ellipsis_mix():
    assert (Agex([o, ..., 3]) == [1, 2, 3])() == [T, T, T]
    assert (Agex([o, ..., 3]) == [None, 2, 3])() == [F, T, T]
    assert (Agex([..., o, None]) == [1, None, 2, None])() == [T, F, T, T]


# --- truthiness and `in` -----------------------------------------------------

def test_result_truthiness_means_every_item_matched():
    assert bool(Agex([1, 2]) == [1, 2])
    assert not bool(Agex([1, 2]) == [1, 3])
    assert not bool(Agex([1, ..., 9]) == [1, 2, 3])


def test_in_checks_use_full_match():
    assert [1, 2] in [Agex([1, o])]
    assert [1, 3] not in [Agex([1, 2])]
    board = [["x", "x", "x"], ["o", "-", "o"], ["-", "-", "-"]]
    assert Agex(["x", "x", "x"]) in board
    assert Agex(["o", "o", "o"]) not in board


# --- shape mismatches ----------------------------------------------------------

@pytest.mark.parametrize(
    "pattern, data",
    [([1, 2], [1, 2, 3]), ([1, o], [1, 2, 3]), ([1, ..., 2, 3], [1, 2])],
)
def test_shape_mismatch_does_not_fit(pattern, data):
    result = Agex(pattern) == data
    assert isinstance(result, AgexResult)
    assert result.fits is False and not result
    assert result() == [F] * len(data)


def test_non_sequence_is_not_a_match():
    assert not (Agex([1, ...]) == 5)
    assert not (Agex([1]) == {"a": 1})


# --- nesting, copying, calling -------------------------------------------------

def test_nested_patterns():
    assert (Agex([[1, ...]]) == [[1, 2, 3]])() == [T]
    assert (Agex([[1, ...], o]) == [[2, 3], 5])() == [F, T]
    assert (Agex([..., [o, "x"], ...]) == [[1, "y"], [2, "x"], 3])() == [T, T, T]
    assert (Agex([(1, o)]) == [(1, 2)])() == [T]


def test_pattern_is_copied():
    items = [1, o]
    pattern = Agex(items)
    items.append(3)
    assert pattern() == [1, o]
    assert bool(pattern == [1, 2])


def test_call_with_arguments_raises():
    with pytest.raises(TypeError):
        Agex([1, 2])(0)


# --- wildcard matcher ----------------------------------------------------------

@pytest.mark.parametrize(
    "pattern, data, expected",
    [
        ([...], [], []),
        ([...], [1, None], [T, F]),
        ([_ > 0, ...], [1, -2, 3], [T, T, T]),
        ([..., _ < 0], [1, 2, -3], [T, T, T]),
    ],
)
def test_wildcard_edge_cases(pattern, data, expected):
    assert (Agex(pattern) == data)() == expected


def test_wildcard_matching_is_fast():
    data = list(range(5000))
    pattern = [..., 10, ..., 2500, ..., 4990, ...]
    start = time.perf_counter()
    result = Agex(pattern) == data
    assert time.perf_counter() - start < 1.0
    assert bool(result)


def _brute_force(pattern, data):
    """Try every placement of the fixed pieces; best score wins, leftmost on ties."""
    pieces = [list(g) for is_ell, g in itertools.groupby(pattern, lambda p: p is ...) if not is_ell]
    if pattern[0] is ...:
        pieces.insert(0, [])
    if pattern[-1] is ...:
        pieces.append([])
    head, *middle, tail = pieces
    n = len(data)
    if sum(map(len, pieces)) > n:
        return [F] * n
    lo, hi = len(head), n - len(tail)

    def placements(i, pos):
        if i == len(middle):
            yield ()
            return
        for s in range(pos, hi - sum(map(len, middle[i:])) + 1):
            for rest in placements(i + 1, s + len(middle[i])):
                yield (s,) + rest

    best, best_result = -1, None
    for starts in placements(0, lo):
        result = [o == x for x in data]
        for j, p in enumerate(head):
            result[j] = p == data[j]
        for j, p in enumerate(tail):
            result[hi + j] = p == data[hi + j]
        for s, piece in zip(starts, middle):
            for j, p in enumerate(piece):
                result[s + j] = p == data[s + j]
        if sum(result) > best:
            best, best_result = sum(result), result
    return best_result


@pytest.mark.parametrize("seed", range(200))
def test_matcher_agrees_with_brute_force(seed):
    rng = random.Random(seed)
    values = [0, 1, 2, None]
    data = [rng.choice(values) for _ in range(rng.randint(0, 8))]
    pattern = [rng.choice(values + [o, ..., ...]) for _ in range(rng.randint(1, 6))]
    if not any(p is ... for p in pattern):  # not `... in pattern`: `o == ...` is True
        pattern.append(...)
    assert (Agex(pattern) == data)() == _brute_force(pattern, data)


@pytest.mark.parametrize("seed", range(25))
def test_spliced_wildcards_always_match_fully(seed):
    # Property: replacing random runs of non-None data with ... must still match everywhere
    rng = random.Random(seed)
    data = [rng.randint(0, 9) for _ in range(rng.randint(0, 12))]
    pattern, i = [], 0
    while i < len(data):
        if rng.random() < 0.3:
            pattern.append(...)
            i += rng.randint(0, 3)
        else:
            pattern.append(data[i])
            i += 1
    if not pattern or rng.random() < 0.5:
        pattern.append(...)
    assert (Agex(pattern) == data)() == [True] * len(data)


# --- non-sequences, `!=` and strings ---------------------------------------

@pytest.mark.parametrize("other", [5, None, {"a": 1}, iter([1, 2]), "ab", b"ab"])
def test_a_non_sequence_never_fits(other):
    result = Agex([1, ...]) == other
    assert isinstance(result, AgexResult) and result.fits is False and not result
    assert (Agex([1, ...]) != other)  # ...and is therefore "not a match"


def test_ne_as_bool_is_not_eq():
    cases = [([1, 2], [1, 3]), ([1, 2], [1, 2]), ([1, 2], [1]), ([o], [None]),
             ([1, ...], []), ([...], []), ([], [])]
    for pattern, items in cases:
        eq, ne = Agex(pattern) == items, Agex(pattern) != items
        assert bool(ne) is (not bool(eq)), (pattern, items)
        assert ne() == [not v for v in eq()]
        assert bool(~ne) is bool(eq) and (~ne)() == eq()


def test_strings_are_single_values_at_every_level():
    assert not (Agex(["a", "b"]) == "ab")
    assert not (Agex([["a", "b"]]) == ["ab"])
    assert Agex(["ab"]) == ["ab"]
    assert Agex([o, "r", ...]) == list("crane")  # match characters explicitly
