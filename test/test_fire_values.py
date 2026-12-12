"""Which values a graph or a query accepts, and how they are stored."""

import enum
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

import pytest

from volve import Nom
from volve.fire import Graph, Label, NodeVar, count

_ = Nom()


class Name(str, enum.Enum):
    """A str enum, which FIRE stores as a plain str."""

    A = "alice"


class Colour(enum.IntEnum):
    """An int enum, which FIRE stores as a plain int."""

    RED = 1


def one_node(properties: dict[str, object]) -> Graph:
    """A graph with a single node that has these properties."""
    g = Graph()
    g.add_node("a", "T", properties)
    return g


def test_subclasses_are_stored_and_compared_as_their_base_type() -> None:
    graph = one_node({"s": Name.A, "i": Colour.RED})
    assert [type(v) for v in graph.node("a").properties.values()] == [str, int]
    t = graph.label("T")()
    query = t[t["s"] == Name.A, t["i"] == {Colour.RED}, t["i"] + Colour.RED == 2, {"s": t["s"]}]
    assert query() == [{"s": "alice"}]


def test_numpy_scalars_are_accepted() -> None:
    numpy = pytest.importorskip("numpy")
    graph = one_node({"i": numpy.int64(2), "b": numpy.bool_(True), "f": numpy.float32(1.5)})
    assert [type(v) for v in graph.node("a").properties.values()] == [int, bool, float]
    t = graph.label("T")()
    query = t[t["i"] == numpy.int64(2), t["b"] == numpy.bool_(True), t["f"] == (_ > numpy.int64(1)), {"n": count()}]
    assert query() == [{"n": 1}]


def test_pandas_values() -> None:
    pandas = pytest.importorskip("pandas")
    graph = one_node({"at": pandas.Timestamp("2020-01-02 03:04:05")})
    assert type(graph.node("a")["at"]) is datetime
    with pytest.raises(ValueError, match="NaT"):
        one_node({"at": pandas.NaT})
    with pytest.raises(ValueError, match="microsecond"):
        one_node({"at": pandas.Timestamp("2020-01-01 00:00:00.000000001")})


def test_unpaired_surrogates_are_refused() -> None:
    with pytest.raises(ValueError, match="surrogate"):
        one_node({"v": chr(0xD800)})


@pytest.mark.parametrize("build", [
    lambda t, when: t["at"] < when,
    lambda t, when: t["at"] == {when},
    lambda t, when: t["at"] == (_ < when),
])
def test_timezone_aware_constants_are_refused_when_the_query_is_written(build: Callable[..., object]) -> None:
    t = Label("T")()
    with pytest.raises(ValueError, match="timezone"):
        t[build(t, datetime(2021, 1, 1, tzinfo=timezone.utc))]


@pytest.mark.parametrize("build", [
    lambda p: p[+p, {"n": count()}],
    lambda p: p[p.exists()],
    lambda p: p[~p],
])
def test_a_pattern_cannot_be_reused_inside_itself(build: Callable[..., Any]) -> None:
    a, b = NodeVar(), NodeVar()
    with pytest.raises(ValueError, match="only one hop"):
        build(a["R"](b)).run(Graph())
