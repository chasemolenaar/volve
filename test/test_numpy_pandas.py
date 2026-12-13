"""volve with numpy and pandas values. Skipped when they aren't installed:
they are the optional `pandas` extra, not dependencies."""

import pytest

np = pytest.importorskip("numpy")
pd = pytest.importorskip("pandas")

from volve import Agex, AgexResult, MultiDimensional, Nom, o  # noqa: E402
from volve.earth.nest import _ as path  # noqa: E402

_ = Nom()


# --- Agex ------------------------------------------------------------------

def test_agex_matches_arrays_and_series_from_either_side():
    a, s = np.array([1, 2, 3]), pd.Series([1, 2, 3])
    for items in (a, s):
        for result in (Agex([1, o, 3]) == items, items == Agex([1, o, 3])):
            assert isinstance(result, AgexResult) and result() == [True, True, True]
        assert Agex([1, ...]) == items
        assert not (Agex([1, 5, 3]) == items) and (Agex([1, 5, 3]) != items)


def test_agex_reads_a_series_by_position_not_label():
    s = pd.Series([1, 2], index=[5, 6])
    assert (Agex([1, ...]) == s)() == [True, True]
    assert (Agex([1, o]) == s)() == [True, True]


def test_nested_arrays_match_nested_patterns():
    assert Agex([[1, o]]) == [np.array([1, 2])]
    assert Agex([np.array([1, 2])]) == [[1, 2]]
    assert not (Agex([np.array([1, 2])]) == [5])


# --- Nom -------------------------------------------------------------------

def test_nom_with_numpy_scalars_and_missing_values():
    adult = (_ >= 18) & (_ < 65)
    assert np.int64(30) == adult and np.float64(30.5) == adult
    assert not (np.nan == adult) and not (pd.NA == adult)
    assert not (pd.NA == (_ == 1)) and not (pd.NaT == (_ > 0))


def test_comparing_an_array_with_a_pattern_is_element_wise():
    assert (np.array([1, 30]) == (_ > 18)).tolist() == [False, True]
    assert (pd.Series([1, 30]) == (_ > 18)).tolist() == [False, True]


# --- MultiDimensional ------------------------------------------------------

def test_slices_fan_out_over_arrays_and_series():
    grid = MultiDimensional(np.arange(6).reshape(2, 3))
    assert grid[:, 1] == [1, 4] and grid[1, 2] == 5 and grid[1:, :] == [[3, 4, 5]]
    assert MultiDimensional({"s": pd.Series([5, 6], index=[9, 8])})["s", :] == [5, 6]


def test_filters_over_arrays_and_numpy_values():
    records = np.array([{"s": np.int64(5)}, {"s": np.int64(70)}])
    assert MultiDimensional(records)[path["s"] > 10] == [{"s": 70}]
    assert MultiDimensional(np.array([3, 30, 300]))[path[()] > 10] == [30, 300]
    assert MultiDimensional([{"s": pd.NA}, {"s": 4}])[path["s"] > 1, "s"] == [4]


def test_comparing_a_whole_array_explains_what_to_do():
    rows = [{"v": np.array([1, 2])}, {"v": np.array([3])}]
    with pytest.raises(TypeError, match="contains"):
        MultiDimensional(rows)[path["v"] == 1]
    assert MultiDimensional(rows)[path["v"].contains(1), "v", 0] == [1]
    assert MultiDimensional(rows)[:, "v", :, path[()] > 1] == [[2], [3]]


def test_a_dataframe_is_not_walked_as_a_sequence():
    df = pd.DataFrame({"name": ["A", "B"], "score": [50, 90]})
    M = MultiDimensional(df)
    assert M["score", 0] == 50
    assert M[:] is None  # iterating a DataFrame gives column names; tables are WATER's job


def test_zero_dimensional_arrays_are_single_values():
    scalar = np.array(5)
    assert (Agex([...]) == scalar).fits is False
    assert MultiDimensional(scalar)[:] is None
    assert MultiDimensional({"v": scalar})["v"] == 5


def test_a_dataframe_is_a_single_value_to_agex():
    assert (Agex(["a", ...]) == pd.DataFrame({"a": [1]})).fits is False


# --- arrays and Series inside the items -------------------------------------

def test_a_plain_value_does_not_match_an_array_or_series_item():
    assert (Agex([1, 2]) == np.array([[1, 2], [3, 4]]))() == [False, False]
    assert (Agex([1, 2]) == [[1, 2], [3, 4]])() == [False, False]  # the same answer as lists
    assert (Agex([1, o]) == [pd.Series([1, 2]), 5])() == [False, True]
    assert bool(Agex([[1, o], [3, ...]]) == np.array([[1, 2], [3, 4]]))  # nested patterns still match


def test_pandas_na_inside_the_items_is_no_match():
    assert (Agex([1, o]) == [pd.NA, 2])() == [False, True]
    assert (Agex([1, ...]) == pd.Series([pd.NA, 2], dtype="object"))() == [False, True]


def test_a_nom_comparison_on_a_whole_array_raises_a_clear_error():
    for check in (lambda: (_ > 0)(np.array([1, 2])),
                  lambda: 3 == (_ == np.array([1, 2])),
                  lambda: (Agex([_ > 0]) == [np.array([1, 2])])()):
        with pytest.raises(TypeError, match="one answer per item"):
            check()
    assert (np.array([1, 2]) == (_ > 1)).tolist() == [False, True]  # numpy applies it per item
    assert (_ > 0)(np.array(5))  # a 0-d array is a single value
