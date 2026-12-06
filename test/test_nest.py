import pytest

from volve import Indexer, IndexPath
from volve.earth.nest import MultiDimensional

_ = Indexer()

ROWS = [
    {"name": "A", "score": 50, "tags": ["x", "y"], "auth": {"value": 50}},
    {"name": "B", "score": 100, "tags": ["y"], "auth": {"value": 100}},
    {"name": "C", "score": 20, "tags": [], "auth": {}},
]
DATA = {"a": {"b": 1}, "c": 2, "rows": ROWS}


def names(result):
    return [r["name"] for r in result]


@pytest.mark.parametrize(
    "cond, expected",
    [
        (_["score"] == 50, ["A"]),
        (_["score"] != 50, ["B", "C"]),
        (_["score"] < 50, ["C"]),
        (_["score"] <= 50, ["A", "C"]),
        (_["score"] > 50, ["B"]),
        (_["score"] >= 50, ["A", "B"]),
        (_["tags"].contains("y"), ["A", "B"]),
    ],
)
def test_filters_on_lists(cond, expected):
    assert names(MultiDimensional(ROWS)[cond]) == expected


def test_filter_after_slice_then_continue():
    assert MultiDimensional(ROWS)[:, _["score"] >= 50, "name"] == ["A", "B"]
    assert MultiDimensional(DATA)["rows", _["auth", "value"] == 100, "name"] == ["B"]


def test_filter_missing_field_does_not_match():
    assert names(MultiDimensional(ROWS)[_["auth", "value"] > 0]) == ["A", "B"]


def test_filter_on_single_value():
    md = MultiDimensional(ROWS[0])
    assert md[_["score"] == 50, "name"] == "A"
    assert md[_["score"] == 99, "name"] is None


def test_in_operator_is_rejected():
    with pytest.raises(TypeError):
        "y" in _["tags"]


def test_index_path_refuses_bool():
    with pytest.raises(TypeError, match="ambiguous"):
        bool(_["a"] == 1)


def test_index_path_repr():
    assert repr(_["name"] == "A") == "_['name'] == 'A'"
    assert repr(_["a", 0]) == "_['a', 0]"


def test_parallel_picks():
    assert MultiDimensional(DATA)[[("a", "b"), "missing", ("a", "zz")]] == [1, None, None]
    assert MultiDimensional(ROWS)[:, ["name", ("auth", "value")]] == [["A", 50], ["B", 100], ["C", None]]


def test_plain_index_path_deep_indexes():
    assert MultiDimensional(ROWS)[:, _["auth", "value"]] == [50, 100, None]


def test_missing_keys_give_none():
    assert MultiDimensional(DATA)["missing"] is None
    assert MultiDimensional(ROWS)[5, "name"] is None
    assert MultiDimensional(ROWS)["name"] is None
    assert MultiDimensional(None)["item", :, "x"] is None


def test_slices():
    cube = MultiDimensional([[[1, 2, 3], [4, 5, 6]], [[7, 8, 9], [10, 11, 12]]])
    assert cube[:, :, 2] == [[3, 6], [9, 12]]
    assert cube[-1, ::-1, 0] == [10, 7]


def test_trees_fixture_events():
    # Same shape as test/data/trees.py `events`
    events = {"item": [{"method": [
        {"name": "Alpha", "request": {"auth": {"value": 50}}},
        {"name": "Beta", "request": {"auth": {"value": 100}}},
    ]}]}
    E = MultiDimensional(events)
    assert E["item", :, "method", :, "name"] == [["Alpha", "Beta"]]
    assert E["item", :, "method", _["request", "auth", "value"] == 50, "name"] == [["Alpha"]]
    assert isinstance(_["x"], IndexPath)
