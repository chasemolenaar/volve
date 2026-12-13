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


def test_stored_none_and_missing_can_be_told_apart():
    rows = [{"v": None}, {}]
    assert MultiDimensional(rows)[:, "v"] == [None, None]
    gone = object()
    assert MultiDimensional(rows, missing=gone)[:, "v"] == [None, gone]
    assert MultiDimensional(rows, missing=gone)[5] is gone
    assert MultiDimensional(rows, missing=gone)[:, ["v", "w"]] == [[None, gone], [gone, gone]]


def test_filters_skip_missing_fields():
    rows = [{"n": "A", "s": 50}, {"n": "B"}, {"n": "C", "s": None}, {"n": "D", "s": 7}]
    md = MultiDimensional(rows)
    assert md[_["s"] != 50, "n"] == ["C", "D"]  # B has no s, so it doesn't match
    assert md[_["s"] == None, "n"] == ["C"]  # noqa: E711 - a stored None does match
    assert md[_["s"] < 100, "n"] == ["A", "D"]


def test_strings_are_leaves():
    assert MultiDimensional("abc")[0] is None
    assert MultiDimensional("abc")[:] is None
    assert MultiDimensional({"name": "Alpha"})["name", 0] is None
    assert MultiDimensional({"name": "Alpha"})["name"] == "Alpha"


def test_deep_paths_do_not_hit_recursion_limit():
    data = 1
    for _i in range(5000):
        data = [data]
    assert MultiDimensional(data)[(0,) * 5000] == 1
    assert MultiDimensional(data)[(0,) * 5001] is None


# --- fixtures from test/data/trees.py --------------------------------------------

@pytest.fixture(scope="module")
def trees():
    import contextlib
    import io
    import pathlib
    import runpy

    path = pathlib.Path(__file__).resolve().parent / "data" / "trees.py"
    with contextlib.redirect_stdout(io.StringIO()):  # it prints when space_services.json is absent
        return runpy.run_path(str(path))


def test_events_fixture(trees):
    E = MultiDimensional(trees["events"])
    assert E["item", :, "method", :, "name"] == [["Alpha", "Beta", "Gamma"], ["Delta"]]
    assert E["item", :, "method", :, "event", 0, "script", "id"] == [["A1", "B1", "B2"], ["C1"]]
    assert E["item", :, "method", _["request", "auth", "value"] >= 100, "name"] == [["Beta", "Gamma"], []]
    assert E["item", :, "method", _["request", "auth", "basic"].contains("token4"), "name"] == [["Gamma"], ["Delta"]]
    assert E["item", 0, "method", :, "request", "auth", "basic", -1] == ["token2", "token3", "token6"]


def test_grades_fixture(trees):
    G = MultiDimensional(trees["grades"])
    scores = G[:, "score"]
    assert len(scores) == 13 and sum(scores) == 249
    assert sum(G[:, "out_of"]) == 290
    assert G[:, _["out_of"] == 10, "score"] == [7, 9, 8, 7, 10]
    assert G["Final", "score"] == 88


def test_api_log_fixture(trees):
    T = MultiDimensional(trees["test"])
    assert T["items", _["code"] == 200, "payload", "event", 0, "script", "id"] == ["A1", "C1"]
    assert T["items", _["code"] >= 400, "status"] == ["Not Found", "Internal Server Error", "Too Many Requests"]
    assert T["items", :, ["code", ("payload", "request", "auth", "value")]] == [
        [200, "X"], [404, None], [500, None], [429, None], [200, "Z"]
    ]
    assert T["metadata", "total_count"] == len(T["items", :, "code"])


def test_cube_fixtures(trees):
    assert MultiDimensional(trees["cube3"])[:, :, 2] == [[3, 6, 9], [12, 15, 18], [21, 24, 27]]
    assert MultiDimensional(trees["cube4"])[0, 0, ::-1] == [4, 3, 2, 1]
    assert MultiDimensional(trees["tessaract2"])[:, :, 0, 1] == [[2, 6], [10, 14]]
    assert isinstance(_["x"], IndexPath)


# --- path against path, chaining, picks, tuples ----------------------------

PAIRS = [{"a": 1, "b": 1}, {"a": 2, "b": 3}, {"a": None}, {"b": 4}, {"a": 5, "b": 4}]


def test_a_filter_can_compare_two_fields():
    M = MultiDimensional(PAIRS)
    assert M[_["a"] == _["b"], "a"] == [1]
    assert M[_["a"] < _["b"], "a"] == [2]
    assert M[_["a"] != _["b"], "a"] == [2, 5]  # rows missing either side never match
    assert MultiDimensional({"x": {"y": 3}, "z": 3})[_["x", "y"] == _["z"], "z"] == 3


def test_comparing_with_a_filter_or_refiltering_raises():
    with pytest.raises(TypeError):
        _["a"] == (_["b"] > 1)
    with pytest.raises(TypeError):
        (_["a"] > 1) < 5
    with pytest.raises(TypeError):
        (_["a"] == _["b"]).condition


def test_paths_chain_by_indexing():
    assert _["a"]["b", 0].path == ("a", "b", 0)
    assert MultiDimensional(DATA)[_["a"]["b"]] == 1
    with pytest.raises(TypeError):
        (_["a"] > 1)["b"]


def test_a_filter_inside_parallel_picks_raises():
    with pytest.raises(TypeError, match="Filter first"):
        MultiDimensional(PAIRS)[:, ["a", _["b"] > 2]]
    assert MultiDimensional(PAIRS)[_["b"] > 2, ["a", "b"]] == [[2, 3], [None, 4], [5, 4]]


def test_a_tuple_inside_a_path_is_spliced_in():
    M = MultiDimensional(DATA)
    assert M[("rows", 0), "name"] == "A"
    assert M[("rows", slice(None)), "name"] == ["A", "B", "C"]
    assert MultiDimensional({("a", "b"): 1})[("a", "b"),] == 1  # a stored tuple key wins


def test_filtering_a_dict_keeps_or_drops_it_slice_to_filter_its_values():
    G = MultiDimensional({"q": {"score": 7}, "t": {"score": 90}})
    assert G[_["score"] > 10] is None
    assert G[:, _["score"] > 10] == [{"score": 90}]


def test_filters_apply_one_after_another():
    people = [{"sex": "M", "age": 40}, {"sex": "F", "age": 50}, {"sex": "M", "age": 20}]
    M = MultiDimensional(people)
    assert M[:, _["sex"] == "M", _["age"] > 30] == [{"sex": "M", "age": 40}]
    assert M[_["sex"] == "M", _["age"] > 30] == [{"sex": "M", "age": 40}]


def test_a_decimal_nan_does_not_match_a_filter():
    from decimal import Decimal

    rows = [{"v": Decimal("NaN")}, {"v": Decimal("5")}, {"v": Decimal("0.5")}]
    J = MultiDimensional(rows)
    assert J[:, _["v"] < 1] == [{"v": Decimal("0.5")}]
    assert J[:, _["v"] > 1] == [{"v": Decimal("5")}]
    assert len(J[:, _["v"] != 1]) == 3  # != on a NaN is a plain True, not an error
    # Path against path, with the NaN on either side
    pairs = MultiDimensional([{"a": Decimal("NaN"), "b": 1}, {"a": 2, "b": Decimal("NaN")}, {"a": 2, "b": 1}])
    assert pairs[:, _["a"] > _["b"]] == [{"a": 2, "b": 1}]
