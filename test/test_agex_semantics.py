import random

import pytest

from volve import Agex, Nom, o

_ = Nom()
T, F = True, False


def test_oh_matches_non_none():
    assert o == 1
    assert o == []
    assert not (o == None)  # noqa: E711
    assert o != None  # noqa: E711 - Oh.__ne__ is the inverse of __eq__
    assert not (o != 0)


def test_oh_is_hashable():
    assert {o: 1}[o] == 1


def test_elementwise_without_wildcards():
    assert (Agex([1, 2, 3]) == [1, 2, 3])() == [T, T, T]
    assert (Agex([1, o, 3]) == [1, None, 4])() == [T, F, F]
    assert (Agex([_ > 0, _ < 0]) == [1, 1])() == [T, F]


def test_ne_negates_elementwise():
    assert (Agex([1, 2]) != [1, 3])() == [F, T]


def test_o_and_ellipsis_mix():
    assert (Agex([o, ..., 3]) == [1, 2, 3])() == [T, T, T]
    assert (Agex([o, ..., 3]) == [None, 2, 3])() == [F, T, T]


def test_shape_mismatch_is_false_not_error():
    assert (Agex([1, 2]) == [1, 2, 3]) is False
    assert (Agex([1, o]) == [1, 2, 3]) is False
    assert (Agex([1, ..., 2, 3]) == [1, 2]) is False
    assert (Agex([1, ...]) == 5) is False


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
