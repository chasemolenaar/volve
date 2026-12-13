"""Unusual inputs: other mappings and sequences, cycles, copies, pickling."""

import copy
import pickle
import types
from collections import OrderedDict, UserDict, UserList, deque

import pytest

from volve import Agex, MultiDimensional, Nom, Tree, o
from volve.air.oh import Oh
from volve.earth.nest import _ as path

_ = Nom()
PROXY = types.MappingProxyType({0: 1, 1: 2})


# --- what counts as a sequence -------------------------------------------

@pytest.mark.parametrize("mapping", [PROXY, UserDict({0: 1}), OrderedDict({0: 1})], ids=type)
def test_any_mapping_is_a_single_value_to_agex(mapping):
    result = Agex([...]) == mapping
    assert result.fits is False and not result


@pytest.mark.parametrize("items", [UserList([1, 2]), deque([1, 2]), range(1, 3)], ids=type)
def test_other_sequences_match(items):
    assert Agex([1, o]) == items
    assert MultiDimensional(items)[:] == [1, 2]


def test_any_mapping_is_sliced_over_its_values_and_walked_by_tree():
    assert MultiDimensional(PROXY)[:] == [1, 2]
    assert MultiDimensional(UserDict(a=1))[:] == [1]
    assert MultiDimensional({"m": PROXY})["m", 1] == 2
    assert MultiDimensional({("a", "b"): 1, "a": {"b": 2}})[("a", "b"),] == 1
    assert [*+Tree({"m": PROXY})] == [("m", 0), ("m", 1)]
    assert MultiDimensional({"m": PROXY})[[*+Tree({"m": PROXY})]] == [*-Tree({"m": PROXY})]


def test_sets_are_not_sequences():
    assert not (Agex([...]) == {1, 2})
    assert MultiDimensional({"s": {1, 2}})["s", :] is None


@pytest.mark.parametrize("pattern", ["ab", b"ab", {"a": 1}, {1, 2}], ids=type)
def test_agex_needs_a_list_of_pattern_items(pattern):
    with pytest.raises(TypeError, match="list of pattern items"):
        Agex(pattern)
    assert Agex(list("ab")) == ["a", "b"]
    assert Agex(x for x in [1, o]) == [1, 2]


# --- cycles ----------------------------------------------------------------

def test_a_tree_that_contains_itself_raises_instead_of_hanging():
    looped = {"a": 1}
    looped["self"] = looped
    with pytest.raises(ValueError, match="contains itself"):
        [*+Tree(looped)]
    items = [1]
    items.append(items)
    with pytest.raises(ValueError, match="contains itself"):
        [*-Tree(items)]
    assert MultiDimensional(looped)["self", "self", "a"] == 1  # a finite path is fine


def test_a_shared_subtree_is_not_a_cycle():
    shared = [1, 2]
    data = {"x": shared, "y": shared}
    assert [*+Tree(data)] == [("x", 0), ("x", 1), ("y", 0), ("y", 1)]
    assert [*-Tree(data)] == [1, 2, 1, 2]


# --- copies and pickling -----------------------------------------------------

def test_o_is_a_singleton():
    assert copy.copy(o) is o and copy.deepcopy(o) is o
    assert pickle.loads(pickle.dumps(o)) is o
    assert isinstance(o, Oh)


def test_patterns_pickle():
    pattern = ((_ > 1) & ~(_ == 5)) | (_ <= -10)
    for loaded in (pickle.loads(pickle.dumps(pattern)), copy.deepcopy(pattern)):
        assert [v == loaded for v in (3, 5, -20, 0)] == [True, False, True, False]
        assert repr(loaded) == repr(pattern)
    agex = pickle.loads(pickle.dumps(Agex([1, o, ..., _ > 2])))
    assert agex == [1, 2, 9, 3]
    filt = pickle.loads(pickle.dumps(path["a"] > 1))
    assert MultiDimensional([{"a": 0}, {"a": 2}])[filt] == [{"a": 2}]


# --- misuse ----------------------------------------------------------------

def test_comparing_two_patterns_raises():
    for build in (lambda: _ == _, lambda: _ < (_ > 1), lambda: _ != (_ == 2)):
        with pytest.raises(TypeError, match="compares two patterns"):
            build()


def test_deeply_nested_tuples_in_a_path():
    nested = ("a",)
    for _i in range(5000):
        nested = (nested,)
    assert MultiDimensional({"a": 1})[nested] == 1


# --- values with no single truth value (arrays, pandas' NA), without numpy --

class _Elementwise:
    """Stands in for a numpy array: it compares item by item, and asking the
    result for one truth value raises ValueError, as numpy does."""

    def __init__(self, *items):
        self.items = items

    def __len__(self):
        return len(self.items)

    def __getitem__(self, i):
        return self.items[i]

    def _compare(self, other, op):
        """One result per item, as an array's comparisons give."""
        return _Elementwise(*(op(x, other) for x in self.items))

    def __eq__(self, other):
        return self._compare(other, lambda x, y: x == y)

    def __gt__(self, other):
        return self._compare(other, lambda x, y: x > y)

    def __bool__(self):
        raise ValueError("The truth value of an array with more than one element is ambiguous")

    __hash__ = None


class _NoTruth:
    """Stands in for pandas' NA: every comparison gives itself, which has no truth value."""

    def __eq__(self, other):
        return self

    def __bool__(self):
        raise TypeError("boolean value of NA is ambiguous")

    __hash__ = None


def test_a_plain_value_never_matches_a_whole_array_like_item():
    rows = _Elementwise(_Elementwise(1, 2), _Elementwise(3, 4))
    result = Agex([1, 2]) == rows
    assert result.fits and result() == [False, False]  # as with lists: 1 == [1, 2] is False
    assert (Agex([1, ...]) == [_Elementwise(1, 2), 5])() == [False, True]


def test_a_missing_value_like_pandas_na_does_not_match_a_plain_value():
    assert (Agex([1, o]) == [_NoTruth(), 2])() == [False, True]


def test_a_nom_comparison_that_gives_one_answer_per_item_explains_itself():
    with pytest.raises(TypeError, match="one answer per item"):
        (_ > 0) == _Elementwise(1, 2)
    # With the array on the left, it compares item by item itself, as numpy does
    assert [bool(r) for r in (_Elementwise(1, 2) == (_ > 1)).items] == [False, True]
    with pytest.raises(TypeError, match="Agex"):
        (Agex([_ > 0]) == [_Elementwise(1, 2)])()
    # A list, by contrast, just can't be compared with a number: no match
    assert not ([1, 2] == (_ > 0))


def test_errors_raised_while_comparing_still_propagate():
    class Broken:
        def __eq__(self, other):
            raise ZeroDivisionError("boom")

    with pytest.raises(ZeroDivisionError):
        Agex([Broken()]) == [1]
