"""The semantics chosen for OPTIONAL (an open question in docs/ideas.py).

``query[+part]`` is a left outer join, as Cypher's OPTIONAL MATCH:

1. The required pattern and its conditions are matched first.
2. Each optional part is then tried per match, in the order written. All its matches are
   kept; if it has none, the match is kept once with the part's new variables null.
3. A condition written inside the part decides which optional matches count. A condition
   on the outer query that mentions an optional variable filters the joined results.
4. A part that continues from a variable an earlier part left null matches nothing.
"""

from collections.abc import Callable
from typing import Any

import pytest

from volve import Nom
from volve.fire import Graph, Label, collect, count
from volve.fire.helpers import is_in

_ = Nom()


@pytest.fixture
def graph() -> Graph:
    """ann -> bo -> cy, ann -> cy, dee alone. Only ann and bo have pets."""
    g = Graph()
    for name in ["ann", "bo", "cy", "dee"]:                              g.add_node(name, "P", {"name": name})
    for pet, kind in [("rex", "dog"), ("tom", "cat"), ("fin", "fish")]:   g.add_node(pet, "Pet", {"kind": kind})
    for a, b in [("ann", "bo"), ("bo", "cy"), ("ann", "cy")]:             g.add_edge(a, "KNOWS", b)
    for owner, pet in [("ann", "rex"), ("ann", "tom"), ("bo", "fin")]:    g.add_edge(owner, "OWNS", pet)
    return g


@pytest.fixture
def labels(graph: Graph) -> tuple[Label, Label]:
    """The P (person) and Pet labels of the graph fixture."""
    return graph.label("P"), graph.label("Pet")


def test_every_match_is_kept_and_missing_ones_are_null(graph: Graph, labels: tuple[Label, Label]) -> None:
    P, Pet = labels
    p, pet = P(), Pet()
    rows = p[+p['OWNS':](pet), p['name'], pet['kind']]()
    assert rows == [("ann", "dog"), ("ann", "cat"), ("bo", "fish"), ("cy", None), ("dee", None)]


def test_the_method_form_is_equivalent(graph: Graph, labels: tuple[Label, Label]) -> None:
    P, Pet = labels
    p, pet = P(), Pet()
    columns = (p['name'], pet['kind'])
    assert p[+p['OWNS':](pet), *columns].run() == p[columns].optional(p['OWNS':](pet)).run()


@pytest.mark.parametrize("wrapped, plain", [
    (lambda p, f, pet: (+p)['KNOWS'](f), lambda p, f, pet: +p['KNOWS'](f)),
    (lambda p, f, pet: (+p)['KNOWS':](f), lambda p, f, pet: +p['KNOWS':](f)),
    (lambda p, f, pet: (+p)[:'KNOWS'](f), lambda p, f, pet: +p[:'KNOWS'](f)),
    (lambda p, f, pet: (+p)['KNOWS':](f)['OWNS':](pet), lambda p, f, pet: +p['KNOWS':](f)['OWNS':](pet)),
    (lambda p, f, pet: (+p)['KNOWS'](f)['OWNS'](pet), lambda p, f, pet: +p['KNOWS'](f)['OWNS'](pet)),
    (lambda p, f, pet: (+p)['KNOWS':](f)[f['name'] == 'cy'], lambda p, f, pet: +p['KNOWS':](f)[f['name'] == 'cy']),
    (lambda p, f, pet: (+p['KNOWS':](f)), lambda p, f, pet: +p['KNOWS':](f)),
    (lambda p, f, pet: (+p['KNOWS':](f))['OWNS':](pet), lambda p, f, pet: +p['KNOWS':](f)['OWNS':](pet)),
])
def test_the_plus_may_sit_on_the_opening_node(graph: Graph, labels: tuple[Label, Label],
                                              wrapped: Callable[..., Any], plain: Callable[..., Any]) -> None:
    P, Pet = labels

    def rows(build: Callable[..., Any]) -> list[Any]:
        p, friend, pet = P(), P(), Pet()
        part = build(p, friend, pet)
        # The pet's kind is a column only when the optional part binds the pet
        if is_in(pet, part.pattern.variables()): columns = [p['name'], friend['name'], pet['kind']]
        else:                                    columns = [p['name'], friend['name']]
        return p[part, columns]()

    assert rows(wrapped) == rows(plain)
    assert any(None in row for row in rows(wrapped))


def test_a_sign_on_a_node_still_sorts_by_its_property(labels: tuple[Label, Label]) -> None:
    P, _Pet = labels
    p = P()
    assert p[p['name'], (+p)['name']]() == [("ann",), ("bo",), ("cy",), ("dee",)]
    assert p[p['name'], (-p)['name']]() == [("dee",), ("cy",), ("bo",), ("ann",)]


def test_an_optional_part_does_not_run_or_unpack(labels: tuple[Label, Label]) -> None:
    P, _Pet = labels
    p = P()
    with pytest.raises(TypeError, match="cannot run on its own"):
        (+p)['KNOWS'](P())()
    with pytest.raises(TypeError, match="not iterable|must be an iterable"):
        [*(+p)['KNOWS'](P())]
    with pytest.raises(TypeError, match="not iterable|must be an iterable"):
        [*+p]


def test_counting_over_an_optional_part(graph: Graph, labels: tuple[Label, Label]) -> None:
    P, Pet = labels
    p = P()
    rows = p[+p['OWNS':](pet := Pet()), {'name': p['name'], 'pets': count(pet)}, +p['name']]()
    assert [r['pets'] for r in rows] == [2, 1, 0, 0]


def test_a_condition_inside_the_part_keeps_unmatched_rows(graph: Graph, labels: tuple[Label, Label]) -> None:
    P, Pet = labels
    p, pet = P(), Pet()
    rows = p[+p['OWNS':](pet)[pet['kind'] == 'dog'], p['name'], pet['kind'], +p['name']]()
    assert rows == [("ann", "dog"), ("bo", None), ("cy", None), ("dee", None)]


def test_a_condition_outside_the_part_filters_rows(graph: Graph, labels: tuple[Label, Label]) -> None:
    P, Pet = labels
    p, pet = P(), Pet()
    rows = p[+p['OWNS':](pet), pet['kind'] == 'dog', p['name']]()
    assert rows == [("ann",)]
    none = p[+p['OWNS':](pet), pet == None, p['name'], +p['name']]()  # noqa: E711
    assert none == [("cy",), ("dee",)]


def test_two_independent_parts_multiply(graph: Graph, labels: tuple[Label, Label]) -> None:
    P, Pet = labels
    p, friend, pet = P[{'name': 'ann'}], P(), Pet()
    rows = p[+p['KNOWS':](friend), +p['OWNS':](pet), friend['name'], pet['kind']]()
    assert len(rows) == 4


def test_a_chained_part_stays_null_after_a_miss(graph: Graph, labels: tuple[Label, Label]) -> None:
    P, Pet = labels
    p, friend, pet = P(), P(), Pet()
    query = p[+p['KNOWS':](friend), +friend['OWNS':](pet), p['name'], friend['name'], pet['kind']]
    rows = query()
    assert ("dee", None, None) in rows and ("cy", None, None) in rows
    assert ("ann", "bo", "fish") in rows and ("ann", "cy", None) in rows


def test_a_later_part_may_test_whether_an_earlier_one_matched(graph: Graph, labels: tuple[Label, Label]) -> None:
    P, Pet = labels
    p, pet, other = P(), Pet(), P()
    query = p[+p['OWNS':](pet), +p['KNOWS':](other)[pet == None], p['name'], other['name']]  # noqa: E711
    rows = query()
    assert ("ann", None) in rows and ("cy", None) in rows and ("bo", None) in rows


def test_a_path_inside_one_part_is_all_or_nothing(graph: Graph, labels: tuple[Label, Label]) -> None:
    P, Pet = labels
    p, friend, pet = P[{'name': 'ann'}], P(), Pet()
    rows = p[+p['KNOWS':](friend)['OWNS':](pet), friend['name'], collect(pet['kind'])]()
    assert rows == [("bo", ["fish"])]


def test_not_exists_inside_a_part(graph: Graph, labels: tuple[Label, Label]) -> None:
    P, _Pet = labels
    p, friend = P(), P()
    query = p[+p['KNOWS':](friend)[~friend['KNOWS':]()], p['name'], friend['name']]
    assert {("ann", "cy"), ("bo", "cy")} <= set(query())


def test_edges_may_repeat_between_the_required_and_optional_parts(graph: Graph, labels: tuple[Label, Label]) -> None:
    P, _Pet = labels
    a, b, c = P(), P(), P()
    rows = a['KNOWS':](b)[+a['KNOWS':](c), count()]()
    # Edge uniqueness is per part (Cypher: per MATCH clause), so c may equal b.
    assert rows == [(5,)]


@pytest.mark.parametrize("build, message", [
    (lambda a, b, c: a[+a['KNOWS':](b)[+b['KNOWS':](c)]], "can only have hops and conditions"),
    (lambda a, b, c: a[+a['KNOWS':](b)[b['name']]], "can only have hops and conditions"),
    (lambda a, b, c: a[+a['KNOWS':](b), ~b['KNOWS':](c)], "optional part"),
])
def test_unsupported_shapes_are_rejected(labels: tuple[Label, Label], build: Callable[..., Any],
                                         message: str) -> None:
    P, _Pet = labels
    with pytest.raises((TypeError, ValueError), match=message):
        build(P(), P(), P())()
