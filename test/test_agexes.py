"""Unit test"""

import pytest

from volve.air.agex import Agex
from volve.air.oh import o

T = True; F = False

# Parametrized so a failure names the exact case
@pytest.mark.parametrize(
    "pattern, data, answer",
    [
        ([1, ..., 4, ..., 7], [1, 2, 3, 4, 5, 6, 7], [T, T, T, T, T, T, T]),
        ([1, ..., -10, 7, ...], [1, 2, 3, 4, 5, 6, 7], [T, T, T, T, T, F, T]),
        ([0, ..., 4], [1, 2, 3, 4], [F, T, T, T]),
        ([..., 2, ..., 3, 9, ...], [2, 5, 2, 3, 9], [T, T, T, T, T]),
        ([..., 4, ...], [1, None, 4, None], [T, F, T, F]),
        ([o, o, o, o], [1, 2, 3, 4], [T, T, T, T]),
    ],
)
def test_all(pattern, data, answer):
    assert (Agex(pattern) == data)() == answer
