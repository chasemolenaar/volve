"""MultiDimensional(..., strict=True): mistakes raise instead of giving empty results."""
import pytest

from volve import MultiDimensional
from volve.earth.nest import MissingError
from volve.earth.nest import _ as path

ROWS = [{"name": "Ada", "age": 36, "tags": ["x"]}, {"name": "Linus", "age": 12, "tags": []}]


def test_lenient_is_still_the_default():
    J = MultiDimensional(ROWS)
    assert J[0, "nmae"] is None
    assert J[:, "nmae"] == [None, None]
    assert J[path["agee"] > 18] == []
    assert J[path["name"] > 5] == []


def test_strict_gives_the_same_answers_when_every_path_exists():
    lenient, strict = MultiDimensional(ROWS), MultiDimensional(ROWS, strict=True)
    for query in [(0, "name"), (slice(None), "age"), (path["age"] > 18, "name"),
                  (slice(None), ["name", "age"]), (path["tags"].contains("x"),),
                  (path["age"] > path["age"],), (1, "tags", slice(None))]:
        assert strict[query] == lenient[query], query


@pytest.mark.parametrize("query", [
    (0, "nmae"),                          # misspelled key
    (5,),                                 # index out of range
    (slice(None), "nmae"),                # in a fan-out
    (0, ["name", "nmae"]),                # in parallel picks
    (0, "name", 0),                       # strings are leaves
    (0, "age", slice(None)),              # slicing a number
])
def test_strict_raises_on_a_missing_key_or_index(query):
    with pytest.raises(MissingError, match="strict=True"):
        MultiDimensional(ROWS, strict=True)[query]
    with pytest.raises(LookupError):
        MultiDimensional(ROWS, strict=True)[query]


def test_strict_filters_raise_on_missing_fields_and_bad_comparisons():
    J = MultiDimensional(ROWS, strict=True)
    with pytest.raises(MissingError, match="agee"):
        J[path["agee"] > 18]
    with pytest.raises(MissingError, match="right-hand"):
        J[path["age"] > path["limit"]]
    with pytest.raises(TypeError, match="couldn't compare"):
        J[path["name"] > 5]


def test_strict_error_names_the_query():
    with pytest.raises(MissingError) as info:
        MultiDimensional({"a": [{"b": 1}]}, strict=True)["a", :, "c"]
    assert "J['a', :, 'c']" in str(info.value)


def test_strict_keeps_stored_none_and_filtered_single_values():
    J = MultiDimensional({"a": None, "d": {"x": 1}}, strict=True)
    assert J["a"] is None                       # stored, not missing
    assert J["d", path["x"] > 5] is None        # a filter dropped it: not an error


def test_strict_is_keyword_only():
    with pytest.raises(TypeError):
        MultiDimensional({}, None, True)
    assert MultiDimensional({}, strict=True).strict is True
