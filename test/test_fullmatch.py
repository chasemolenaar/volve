"""Agex.fullmatch(items) must always equal bool(Agex(...) == items)."""
import random
import time

import pytest

from volve import Agex, Nom, o

_ = Nom()
FIVE_OR_NONE = (_ == 5) | (_ == None)  # noqa: E711 - a pattern element that accepts None


def test_examples():
    assert Agex([1, o, 3]).fullmatch([1, 2, 3])
    assert not Agex([1, o, 3]).fullmatch([1, 2, 4])
    assert Agex([1, ..., 9]).fullmatch([1, 2, 3, 9])
    assert not Agex([1, ..., 9]).fullmatch([1, None, 9])      # ... skips only non-None items
    assert Agex([..., None, ...]).fullmatch([1, None, 2])     # a None pattern item can match None
    assert not Agex([1]).fullmatch(5) and not Agex([1]).fullmatch("1")
    assert Agex([[1, ...], o]).fullmatch([[1, 2], 5])
    assert Agex([1, o]).fullmatch(Agex([1, 2]))


def test_the_first_fitting_placement_is_not_always_the_right_one():
    # Placing the piece at 5 leaves None for the last ... to cover; it has to go on the None
    assert Agex([..., FIVE_OR_NONE, ...]).fullmatch([5, None])
    assert bool(Agex([..., FIVE_OR_NONE, ...]) == [5, None])


def test_a_reachable_spot_inside_a_skipped_stretch_is_kept():
    # After placing a piece, the pass jumps ahead; a spot it jumps over can still be
    # where the next ... starts. Found by fuzzing: forgetting that spot gives False.
    pattern = [..., FIVE_OR_NONE, ..., FIVE_OR_NONE, ...]
    data = [5, 1, 5, 5, None, 5, None]
    assert Agex(pattern).fullmatch(data) is True
    assert bool(Agex(pattern) == data) is True
    assert Agex([..., FIVE_OR_NONE, ..., None, ...]).fullmatch([5, None, 5])


def random_pattern(rng):
    """A random pattern of 1 to 7 elements, mixing values, o, ... and Logexes."""
    choices = [0, 1, 2, None, o, o, ..., ..., _ > 0, FIVE_OR_NONE, 5]
    return [rng.choice(choices) for _i in range(rng.randint(1, 7))]


@pytest.mark.parametrize("seed", range(6))
def test_agrees_with_eq(seed):
    rng = random.Random(seed)
    for _i in range(1500):
        pattern = random_pattern(rng)
        data = [rng.choice([0, 1, 2, 5, None, None, 7]) for _j in range(rng.randint(0, 10))]
        assert Agex(pattern).fullmatch(data) == bool(Agex(pattern) == data), (pattern, data)
        assert Agex(pattern).fullmatch(tuple(data)) == bool(Agex(pattern) == data), (pattern, data)


def test_stops_early():
    big = list(range(1, 1_000_001))
    start = time.perf_counter()
    assert not Agex([0, ...]).fullmatch(big)              # the first item already fails
    assert not Agex([..., 0, ...]).fullmatch(big[:10] + [None] + big)  # the None ends every gap
    assert time.perf_counter() - start < 0.5
