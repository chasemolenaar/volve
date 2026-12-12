"""The in-memory graph: indexes, adjacency, ids and property values."""

from datetime import date, datetime, timezone

import pytest

from volve.fire import Graph


def test_indexes_and_adjacency() -> None:
    g = Graph()
    a = g.add_node("a", ["Person", "Admin"], {"name": "A"})
    g.add_node("b", "Person")
    e = g.add_edge(a, "KNOWS", "b", {"since": 2020})
    assert [n.id for n in g.nodes("Person")] == ["a", "b"]
    assert [n.id for n in g.nodes("Admin")] == ["a"]
    assert g.nodes("Nobody") == []
    assert g.edges("KNOWS") == [e] == g.outgoing("a", "KNOWS") == g.incoming("b", "KNOWS")
    assert g.outgoing("b", "KNOWS") == []
    assert g.node("a")["name"] == "A" and g.node("a")["missing"] is None


def test_parallel_edges_and_generated_ids_skip_taken_ones() -> None:
    g = Graph()
    g.add_node("a")
    g.add_edge("a", "R", "a", id="e1")
    assert g.add_edge("a", "R", "a").id == "e2"
    assert len(g.outgoing("a", "R")) == 2


def test_none_means_absent() -> None:
    g = Graph()
    assert "x" not in g.add_node("a", properties={"x": None}).properties


def test_properties_are_read_only() -> None:
    g = Graph()
    node = g.add_node("a", properties={"x": 1})
    with pytest.raises(TypeError):
        node.properties["x"] = 2


@pytest.mark.parametrize("value, error", [
    ([1, 2], TypeError), ({"a": 1}, TypeError), (b"x", TypeError), (float("nan"), ValueError),
    (float("inf"), ValueError), (datetime(2026, 1, 1, tzinfo=timezone.utc), ValueError),
])
def test_unsupported_property_values(value: object, error: type[Exception]) -> None:
    with pytest.raises(error):
        Graph().add_node("a", properties={"x": value})


def test_dates_are_supported() -> None:
    g = Graph()
    g.add_node("a", properties={"d": date(2026, 1, 2), "t": datetime(2026, 1, 2, 3, 4)})


def test_duplicates_and_unknown_nodes_are_rejected() -> None:
    g = Graph()
    g.add_node("a")
    with pytest.raises(ValueError):
        g.add_node("a")
    with pytest.raises(KeyError):
        g.add_edge("a", "R", "ghost")
    g.add_edge("a", "R", "a", id="x")
    with pytest.raises(ValueError):
        g.add_edge("a", "R", "a", id="x")


def test_equality_distinguishes_value_types() -> None:
    one, true = Graph(), Graph()
    one.add_node("a", properties={"x": 1})
    true.add_node("a", properties={"x": True})
    assert one != true
