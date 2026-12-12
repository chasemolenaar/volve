"""Ply ``>>``, shovel ``<<`` and edge types as objects, from the maintainer's notes of 2026-12-05."""

from collections.abc import Callable
from typing import Any

import pytest

from volve.fire import Graph, Pattern, Rel, RelType

FRIENDS, KNOWS = RelType("FRIENDS"), RelType("KNOWS")
ACTED_IN, DIRECTED, WIN = RelType("ACTED_IN"), RelType("DIRECTED"), RelType("WIN")


def names(rows: list[Any]) -> list[tuple[object, ...]]:
    """The names of each row of nodes."""
    return [tuple(node["name"] for node in row) for row in rows]


@pytest.fixture
def people() -> Graph:
    """Ann -> Bob -> Cy -> Di, joined by FRIENDS edges."""
    g = Graph()
    for i, name in enumerate(["Ann", "Bob", "Cy", "Di"]):
        g.add_node(name, "User", {"name": name, "age": 20 + i})
    for a, b in [("Ann", "Bob"), ("Bob", "Cy"), ("Cy", "Di")]:
        g.add_edge(a, "FRIENDS", b)
    return g


# --- ply ------------------------------------------------------------------------------------


def test_ply_equals_a_chain(people: Graph) -> None:
    User = people.label("User")
    chained = (u := User())[FRIENDS:](f := User())[FRIENDS:](ff := User())[u, f, ff]
    plied = ((u := User())[FRIENDS:] >> (f := User())[FRIENDS:] >> (ff := User()))[u, f, ff]
    assert names(chained()) == names(plied()) == [("Ann", "Bob", "Cy"), ("Bob", "Cy", "Di")]


def test_ply_joins_stored_stems(people: Graph) -> None:
    User = people.label("User")
    my_friends = (u := User[{'name': 'Ann'}])[FRIENDS:]
    friends_of_friends = (f := User())[FRIENDS:](ff := User())
    assert names((my_friends >> friends_of_friends)[u, f, ff]()) == [("Ann", "Bob", "Cy")]


def test_ply_reassignment(people: Graph) -> None:
    User = people.label("User")
    a, c, e = User(), User(), User()
    stem = a[FRIENDS:]
    stem >>= c[FRIENDS:](e)
    assert names(stem[a, c, e]()) == names(a[FRIENDS:](c)[FRIENDS:](e)[a, c, e]())


def test_ply_accepts_a_label_and_keeps_direction(people: Graph) -> None:
    User = people.label("User")
    x = User[{'name': 'Bob'}]
    assert names((x[:FRIENDS] >> User)[x]()) == [("Bob",)]


def test_ply_inside_an_optional_part(people: Graph) -> None:
    User = people.label("User")
    x, y = User(), User()
    rows = x[+(x[FRIENDS:] >> y), x['name'], y['name']]()
    assert rows == [("Ann", "Bob"), ("Bob", "Cy"), ("Cy", "Di"), ("Di", None)]


@pytest.mark.parametrize("right", [lambda U: 5, lambda U: +U()[FRIENDS](U())])
def test_ply_right_side_must_start_with_a_node(people: Graph, right: Callable[..., Any]) -> None:
    User = people.label("User")
    with pytest.raises(TypeError, match=">>"):
        User()[FRIENDS] >> right(User)


def test_ply_left_side_must_be_a_stem(people: Graph) -> None:
    User = people.label("User")
    with pytest.raises(TypeError, match="stem"):
        User()[FRIENDS](User()) >> User()


# --- edge types as objects ------------------------------------------------------------------


@pytest.fixture
def movies() -> Graph:
    """Keanu Reeves and four movies, joined by edges of several types."""
    g = Graph()
    g.add_node("keanu", "Actor", {"name": "Keanu Reeves"})
    for m in ["Matrix", "Dracula", "Speed", "Gone"]:
        g.add_node(m, "Movie", {"name": m})
    g.add_node("oscar", "Award", {"name": "Oscar", "Oscar": "Costume Design"})
    g.add_edge("keanu", "ACTED_IN", "Matrix")
    g.add_edge("keanu", "ACTED_IN", "Dracula")
    g.add_edge("keanu", "DIRECTED", "Speed")
    g.add_edge("Dracula", "WIN", "oscar")
    return g


def test_alternation_and_negation(movies: Graph) -> None:
    Actor, Movie, Award = (movies.label(n) for n in ("Actor", "Movie", "Award"))
    query = (Actor[{'name': 'Keanu Reeves'}])[ACTED_IN | DIRECTED](m := Movie())[~WIN](
        Award[{'Oscar': 'Costume Design'}])
    assert sorted(names(query[m]())) == [("Matrix",), ("Speed",)]


def test_a_negated_hop_ends_the_chain(movies: Graph) -> None:
    Movie = movies.label("Movie")
    with pytest.raises(TypeError, match="negated hop"):
        Movie()[~WIN](Movie())[WIN]


def test_edge_variables_from_types(movies: Graph) -> None:
    Actor, Movie = movies.label("Actor"), movies.label("Movie")
    m = Movie()
    r = (ACTED_IN | DIRECTED)()
    assert isinstance(r, Rel)
    rows = Actor()[r:](m)[m['name']]()
    assert sorted(rows) == [("Dracula",), ("Matrix",), ("Speed",)]


def test_string_alternation_and_parallel_edges(people: Graph) -> None:
    people.add_edge("Ann", "KNOWS", "Bob", {"since": 2024})
    User = people.label("User")
    x, y = User(), User()
    either = sorted(names(x["FRIENDS" | KNOWS:](y)[x, y]()))
    assert either == [("Ann", "Bob"), ("Ann", "Bob"), ("Bob", "Cy"), ("Cy", "Di")]
    assert names(x[[FRIENDS, KNOWS[{'since': 2024}]]:](y)[x, y]()) == [("Ann", "Bob")]
    assert names(x[[FRIENDS, KNOWS[{'since': 2023}]]:](y)[x, y]()) == []


# --- shovel ---------------------------------------------------------------------------------


def test_shovel_adds_nodes_and_returns_the_label() -> None:
    g = Graph()
    Person = g.label("Person")
    label = Person
    Person <<= {'name': 'Alice', 'age': 30}
    Person << {'name': 'Bob'} << {'name': 'Cy'}
    assert Person is label
    assert sorted(n["name"] for n in g.nodes("Person")) == ["Alice", "Bob", "Cy"]


def test_shovel_adds_edges_between_matches() -> None:
    g = Graph()
    Person = g.label("Person")
    Person <<= {'name': 'Alice'}
    Person <<= {'name': 'Bob'}
    Person <<= (Person[{'name': 'Alice'}])['FRIENDS'](Person[{'name': 'Bob'}])
    Person <<= (Person[{'name': 'Alice'}])[[FRIENDS, {'KNOWS': {'since': 2024}}]](Person[{'name': 'Bob'}])
    Person <<= (Person[{'name': 'Alice'}])[[FRIENDS, KNOWS[{'since': 2025}]]](Person[{'name': 'Bob'}])
    edges = sorted(((g.node(e.source)["name"], e.type, g.node(e.target)["name"], dict(e.properties))
                    for e in g.edges()), key=repr)
    assert edges == [
        ("Alice", "FRIENDS", "Bob", {}),
        ("Alice", "FRIENDS", "Bob", {}),
        ("Alice", "FRIENDS", "Bob", {}),
        ("Alice", "KNOWS", "Bob", {"since": 2024}),
        ("Alice", "KNOWS", "Bob", {"since": 2025}),
    ]


def test_shovel_respects_direction_and_conditions(people: Graph) -> None:
    User = people.label("User")
    x, y = User(), User()
    User <<= x[:'FOLLOWS'](y)[x['age'] < 21, y['name'] == 'Di']
    [edge] = people.edges("FOLLOWS")
    assert (edge.source, edge.target) == ("Di", "Ann")


def test_shovel_only_where_no_edge_exists(people: Graph) -> None:
    User = people.label("User")
    a, b = User[{'name': 'Ann'}], User()
    User <<= a['FRIENDS':](b)[~a['FRIENDS'](b), b['name'] != 'Ann']
    assert sorted(e.target for e in people.outgoing("Ann", "FRIENDS")) == ["Bob", "Cy", "Di"]


@pytest.mark.parametrize("build, message", [
    (lambda U: U()[ACTED_IN | DIRECTED](U()), "one type"),
    (lambda U: U()[KNOWS[{'since': [1, 2]}]](U()), "not supported"),
    (lambda U: U()[(r := KNOWS())](U())[r['since'] == 1], "does not exist yet"),
    (lambda U: U()["R":], "needs a target"),
    (lambda U: +U()["R":], "needs a target"),
    (lambda U: 5, "shovel"),
])
def test_shovel_errors_write_nothing(people: Graph, build: Callable[..., Any], message: str) -> None:
    User = people.label("User")
    before = len(people.edges())
    with pytest.raises(TypeError, match=message):
        User << build(User)
    assert len(people.edges()) == before


def test_shovel_needs_a_bound_label() -> None:
    from volve.fire import Label
    with pytest.raises(ValueError, match="graph.label"):
        Label("Person") << {'name': 'Alice'}


@pytest.mark.parametrize("build, message", [
    (lambda U: Pattern.starting_at(U()), "at least one hop"),
    (lambda U: (x := U())['R':](U())[x['name']], "shovelled into a graph"),
])
def test_shovel_rejects_patterns_it_cannot_write(people: Graph, build: Callable[..., Any], message: str) -> None:
    User = people.label("User")
    with pytest.raises(TypeError, match=message):
        User << build(User)


def test_a_bad_edge_property_stops_the_whole_shovel(people: Graph) -> None:
    # FRIENDS would be written first if the KNOWS values were only checked on write.
    User = people.label("User")
    before = len(people.edges())
    with pytest.raises(TypeError, match="not supported"):
        User << User()[[FRIENDS, KNOWS[{'since': [1, 2]}]]](User())
    assert len(people.edges()) == before


def test_shovel_keeps_conditions_after_edge_properties(people: Graph) -> None:
    User = people.label("User")
    x, y = User[{'name': 'Ann'}], User()
    User <<= x[KNOWS[{'since': 2024}]:](y)[y['name'] == 'Di']
    assert [(e.source, e.target, dict(e.properties)) for e in people.edges("KNOWS")] == [("Ann", "Di", {"since": 2024})]


def test_shovel_honours_simple(people: Graph) -> None:
    User = people.label("User")
    User <<= User()['SELF':](User()).simple()
    assert all(e.source != e.target for e in people.edges("SELF"))
    assert len(people.edges("SELF")) == 12
