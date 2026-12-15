"""Binding across hops, backtracking, cycles, direction, DISTINCT, aggregation and ordering."""

import itertools
import random
from collections.abc import Callable
from functools import reduce
from typing import Any

import pytest

from volve import Agex, Nom, Pod, o
from volve.fire import Edge, Graph, Label, NodeVar, Pattern, Rel, avg, collect, count, matches, greatest, least, total

_ = Nom()


def ids(rows: list[Any]) -> list[tuple[str, ...]]:
    """The node ids of each row of nodes."""
    return [tuple(node.id for node in row) for row in rows]


def chain(*edges: tuple[str, str], label: str = "N") -> Graph:
    """A graph with one R edge per (source, target) pair, adding nodes as needed."""
    g = Graph()
    nodes = dict.fromkeys(node for edge in edges for node in edge)  # each node once, in order of appearance
    for node in nodes:             g.add_node(node, label, {"name": node})
    for source, target in edges:   g.add_edge(source, "R", target)
    return g


# --- binding and backtracking -------------------------------------------------------------


def test_a_variable_keeps_its_binding_across_hops() -> None:
    # Only a->b->c closes back to a; a->b->d is a dead end the search must back out of.
    N = chain(("a", "b"), ("b", "c"), ("c", "a"), ("b", "d")).label("N")
    x, y, z = N(), N(), N()
    triangle = x['R':](y)['R':](z)['R':](x)
    assert ids(triangle[x, y, z]) == [("a", "b", "c"), ("b", "c", "a"), ("c", "a", "b")]


def test_branching_patterns_share_the_start_variable() -> None:
    N = chain(("a", "b"), ("a", "c")).label("N")
    x, y, z = N(), N(), N()
    fork = x['R':](y) & x['R':](z)
    # Two different edges are needed, so y and z cannot be the same node here.
    assert ids(fork[x, y, z]) == [("a", "b", "c"), ("a", "c", "b")]


def test_disconnected_patterns_are_a_cartesian_product() -> None:
    g = Graph()
    for n in "ab": g.add_node(n, "A")
    g.add_node("c", "B")
    x, y = g.label("A")(), g.label("B")()
    both = Pattern.starting_at(x) & Pattern.starting_at(y)
    assert ids(both[x, y]) == [("a", "c"), ("b", "c")]


def test_filters_on_label_and_conditions(social: Graph) -> None:
    User = social.label("User")
    b = User()
    query = User[{'name': 'Alice'}]['FRIENDS_WITH':](b)[b['age'] > 30, b['name']]
    assert query() == [("Carol",)]


def test_dict_filter_values(social: Graph) -> None:
    User = social.label("User")

    def pick(spec: dict[str, object]) -> list[str]:
        u = User[spec]
        return sorted(node["name"] for (node,) in u[u])

    assert pick({'age': _ >= 41}) == ["Carol", "Erin"]
    assert pick({'age': (_ > 20) & (_ < 35)}) == ["Alice", "Bob"]
    assert pick({'name': ['Alice', 'Bob', 'Zed']}) == ["Alice", "Bob"]
    assert pick({'name': {'Alice'}}) == ["Alice"]
    assert pick({'age': None}) == ["Frank"]
    assert len(pick({'age': o})) == 5
    assert pick({'age': Pod(lambda v: v % 2 == 0, "even")}) == ["Alice", "Erin"]


def test_opaque_pods_run_in_memory(social: Graph) -> None:
    u = social.label("User")()
    even = Pod(lambda v: v % 2 == 0, "even")
    assert sorted(n.id for (n,) in u[u['age'] == even, u]) == ["alice", "erin"]


def test_agex_row_condition(social: Graph) -> None:
    User = social.label("User")
    a, b = User(), User()
    query = a['FRIENDS_WITH':](b)[matches(Agex(['Alice', o, _ > 30]), a['name'], b['name'], b['age']), b['name']]
    assert query() == [("Carol",)]


def test_agex_row_condition_rejects_ellipsis_and_wrong_width(social: Graph) -> None:
    a = social.label("User")()
    with pytest.raises(ValueError):
        matches(Agex([..., 1]), a['age'], a['name'])
    with pytest.raises(ValueError):
        matches(Agex([1]), a['age'], a['name'])


# --- unknown values -----------------------------------------------------------------------


def test_missing_values_are_unknown_even_under_negation(social: Graph) -> None:
    u = social.label("User")()
    older = sorted(n.id for (n,) in u[u['age'] > 30, u])
    not_older = sorted(n.id for (n,) in u[~(u['age'] > 30), u])
    assert older == ["alice", "carol", "erin"]
    assert not_older == ["bob", "dave"]  # Frank has no age: neither
    assert [n.id for (n,) in u[(u['age'] > 30) | (u['name'] == 'Frank'), u]][-1] == "frank"
    assert [n.id for (n,) in u[u['age'] == None, u]] == ["frank"]  # noqa: E711


@pytest.mark.parametrize("value, other", [(True, 1), (1, "1"), ("true", True)])
def test_values_of_different_kinds_are_never_equal(value: object, other: object) -> None:
    g = Graph()
    g.add_node("a", properties={"x": value})
    v = NodeVar()
    assert v[v['x'] == other, v].run(g) == []
    assert len(v[v['x'] != other, v].run(g)) == 1
    assert v[v['x'] < other, v].run(g) == []


def test_arithmetic_and_division_by_zero() -> None:
    g = Graph()
    g.add_node("a", "N", {"p": 7, "q": 2})
    g.add_node("b", "N", {"p": 7, "q": 0})
    n = g.label("N")()
    assert n[n['p'] / n['q'] > 3, n['p'] * n['q'] + 1]() == [(15,)]
    assert n[n['p'] / n['q']]() == [(3.5,), (None,)]


# --- direction and edges ------------------------------------------------------------------


def test_directions() -> None:
    N = chain(("a", "b"), ("c", "a")).label("N")
    start = N[{'name': 'a'}]
    out, into, either = N(), N(), N()
    assert ids(start['R':](out)[out]) == [("b",)]
    assert ids(start[:'R'](into)[into]) == [("c",)]
    assert ids(start['R'](either)[either]) == [("b",), ("c",)]


def test_double_colon_slice_is_the_same_as_incoming() -> None:
    # docs/ideas.py proposes `[:'R':]` for "either direction", but Python builds the same
    # slice object as `[:'R']`, so the two cannot be told apart. Undirected is `['R']`.
    N = chain(("a", "b"), ("c", "a")).label("N")
    n = N()
    assert ids(N[{'name': 'a'}][:'R':](n)[n]) == [("c",)]


def test_undirected_self_loop_matches_once() -> None:
    N = chain(("a", "a")).label("N")
    x, y = N(), N()
    assert ids(x['R'](y)[x, y]) == [("a", "a")]
    assert ids(x['R'](x)[x]) == [("a",)]


def test_parallel_edges_each_produce_a_match() -> None:
    g = chain(("a", "b"))
    g.add_edge("a", "R", "b", {"w": 2})
    N = g.label("N")
    x, y, r = N(), N(), Rel("R")
    assert len(x['R':](y)[y]()) == 2
    assert x[r:](y)[r['w']]() == [(None,), (2,)]
    assert x[Rel("R", {'w': _ > 1}):](y)[y['name']]() == [("b",)]


def test_edge_variable_can_be_selected() -> None:
    g = chain(("a", "b"))
    x, r = g.label("N")(), Rel("R")
    [(edge,)] = x[r:]()[r]
    assert (edge.source, edge.target, edge.type) == ("a", "b", "R")


def test_an_edge_variable_in_an_undirected_hop() -> None:
    g = chain(("a", "b"))
    x, y, r = g.label("N")(), g.label("N")(), Rel("R")
    assert ids(x[r](y)[x, y]) == [("a", "b"), ("b", "a")]
    assert [edge.id for (edge,) in x[r](y)[r]] == ["e1", "e1"]


def test_an_edge_variable_cannot_be_reused() -> None:
    x, r = Label("N")(), Rel("R")
    with pytest.raises(ValueError):
        x[r:]()[r:]()


@pytest.mark.parametrize("build", [
    lambda x, y, z, r: x[r:](y)[y[r:](z).exists()],
    lambda x, y, z, r: x[r:](y)[~y[r:](z)],
    lambda x, y, z, r: x[r:](y)[+y[r:](z)],
    lambda x, y, z, r: x[+x[r:](y), +x[r:](z)],
])
def test_an_edge_variable_cannot_be_reused_in_another_scope(social: Graph, build: Callable[..., Any]) -> None:
    """Which scope would bind it is unclear, so this is refused."""
    User = social.label("User")
    with pytest.raises(ValueError, match="only one hop"):
        build(User(), User(), User(), Rel("FRIENDS_WITH"))()


def test_one_exists_condition_may_be_used_twice(social: Graph) -> None:
    User = social.label("User")
    u = User()
    has_friend = u[Rel("FRIENDS_WITH"):](User).exists()
    query = u[(has_friend & (u['age'] > 40)) | (has_friend & (u['age'] < 30)), u['name'], +u['name']]
    assert query() == [("Bob",), ("Carol",), ("Erin",)]


def test_a_list_filter_keeps_values_of_different_kinds_apart() -> None:
    """Regression: converting the list to a set merged 1 and True."""
    g = Graph()
    g.add_node("bool", "N", {"x": True})
    g.add_node("int", "N", {"x": 1})
    u = g.label("N")[{'x': [1, True]}]
    assert ids(u[u]) == [("bool",), ("int",)]


# --- cycles -------------------------------------------------------------------------------


def test_an_edge_is_not_walked_back_over() -> None:
    N = chain(("a", "b")).label("N")
    x, y, z = N(), N(), N()
    assert x['R'](y)['R'](z)[x, z]() == []


def test_edge_uniqueness_allows_revisiting_a_node_through_new_edges() -> None:
    N = chain(("a", "b"), ("b", "c"), ("c", "a")).label("N")
    x, y, z, w = N(), N(), N(), N()
    path = N[{'name': 'a'}]['R':](y)['R':](z)['R':](w)
    assert ids(path[y, z, w]) == [("b", "c", "a")]


def test_simple_paths_never_revisit_a_node() -> None:
    N = chain(("a", "b"), ("b", "c"), ("c", "a"), ("c", "d")).label("N")
    start, y, z, w = N[{'name': 'a'}], N(), N(), N()
    path = start['R':](y)['R':](z)['R':](w)
    assert ids(path[w]) == [("a",), ("d",)]
    assert ids(path.simple()[w]) == [("d",)]


def test_a_long_cycle_terminates() -> None:
    ring = [(f"n{i}", f"n{(i + 1) % 50}") for i in range(50)]
    N = chain(*ring).label("N")
    pattern = N[{'name': 'n0'}]['R'](N)
    for _hop in range(59): pattern = pattern['R'](N)
    # 60 hops need 60 distinct edges and the ring only has 50.
    assert pattern() == []


# --- DISTINCT, aggregation, ordering ------------------------------------------------------


def test_distinct_via_underscore_and_method(social: Graph) -> None:
    User = social.label("User")
    a, b, c = User(), User(), User()
    two_hops = User[{'name': 'Alice'}]['FRIENDS_WITH'](b)['FRIENDS_WITH'](c)
    assert len(two_hops[c['name']]()) == 5
    unique = [("Bob",), ("Carol",), ("Dave",), ("Erin",)]
    assert sorted(two_hops[c['name'](_)]) == unique
    assert sorted(two_hops[c['name']].distinct()) == unique
    assert len(two_hops[c(_)]()) == 4


def test_grouping_and_aggregates(social: Graph) -> None:
    User = social.label("User")
    u, f = User(), User()
    rows = u['FRIENDS_WITH'](f)[
        {'name': u['name'], 'n': count(f), 'oldest': greatest(f['age']), 'youngest': least(f['age']),
         'total': total(f['age']), 'mean': avg(f['age']), 'who': collect(f['name'])},
        -count(f), +u['name'],
    ][:2]()
    assert [r['name'] for r in rows] == ["Carol", "Bob"]
    assert rows[0] == {'name': 'Carol', 'n': 4, 'oldest': 52, 'youngest': 19, 'total': 132, 'mean': 33.0,
                       'who': ['Alice', 'Bob', 'Dave', 'Erin']}


def test_aggregates_over_nothing(social: Graph) -> None:
    u = social.label("User")()
    nobody = u[u['name'] == 'Nobody', {'n': count(u), 'all': count(), 'total': total(u['age']),
                                       'mean': avg(u['age']), 'low': least(u['age']), 'list': collect(u)}]
    assert nobody() == [{'n': 0, 'all': 0, 'total': 0, 'mean': None, 'low': None, 'list': []}]
    assert u[u['name'] == 'Nobody', {'name': u['name'], 'n': count(u)}]() == []


def test_count_skips_nulls_and_distinct(social: Graph) -> None:
    u = social.label("User")()
    f = social.label("User")()
    pattern = u['FRIENDS_WITH'](f)
    assert pattern[{'rows': count(), 'ages': count(f['age']), 'people': count(f(_))}]() == [
        {'rows': 14, 'ages': 13, 'people': 6}]


def test_ordering_nulls_and_slices(social: Graph) -> None:
    u = social.label("User")()
    names = lambda query: [row[0] for row in query]
    assert names(u[u['name'], +u['age']]) == ["Dave", "Bob", "Alice", "Carol", "Erin", "Frank"]
    assert names(u[u['name'], -u['age']]) == ["Frank", "Erin", "Carol", "Alice", "Bob", "Dave"]
    assert names(u[u['name'], +u['name']][1:3]) == ["Bob", "Carol"]
    assert names(u[u['name'], +u['name']][4:]) == ["Erin", "Frank"]


def test_results_without_selection(social: Graph) -> None:
    User = social.label("User")
    a, b = User(), User()
    found = a['FRIENDS_WITH':](b)[a['name'] == 'Erin']()
    assert [(m[a].id, m[b].id) for m in found] == [("erin", "frank")]


# --- exists -------------------------------------------------------------------------------


def test_not_exists(social: Graph) -> None:
    User = social.label("User")
    u = User()
    loners = u[~u['FRIENDS_WITH':](), u['name']]
    assert loners() == [("Dave",), ("Frank",)]
    assert u[u['FRIENDS_WITH':]().exists(), count()]() == [(4,)]


def test_exists_with_conditions_referencing_outer_variables(social: Graph) -> None:
    User = social.label("User")
    u, older = User(), User()
    eldest_among_friends = u[~u['FRIENDS_WITH'](older)[older['age'] > u['age']], u['age'] != None, u['name']]
    assert eldest_among_friends() == [("Erin",)]


# --- guard rails --------------------------------------------------------------------------


@pytest.mark.parametrize("build", [
    lambda u, v: u[v['name']],                                     # unbound variable
    lambda u, v: u[v['name'] == 'x', u],                            # unbound in a condition
    lambda u, v: u[u['name'], -v['age']],                           # unbound order key
    lambda u, v: u[{'n': count(u)}, +u['age']],                     # order key outside the group
    lambda u, v: u[u['name'](_), +u['age']],                        # order key outside DISTINCT
])
def test_invalid_patterns_are_rejected_before_running(social: Graph, build: Callable[..., Any]) -> None:
    User = social.label("User")
    with pytest.raises(ValueError):
        build(User(), User())()


@pytest.mark.parametrize("build", [
    lambda u: u[u['age'] > 1 and u['age'] < 5],
    lambda u: u[1 < u['age'] < 5],
    lambda u: u[not u['age'] > 1],
    lambda u: u[_ > 5],
    lambda u: u[u['name']['first']],
    lambda u: u['KNOWS':][u],
    lambda u: u['KNOWS':]() | u,
    lambda u: u[count(u) > 1],
    lambda u: u[{*u['name']}],
    lambda u: [*u],
    lambda u: u[o == u['name']],
    lambda u: u[u['name']]['KNOWS':](),            # a hop after selecting
    lambda u: u[u['age'] == u],
])
def test_misuse_fails_loudly(social: Graph, build: Callable[..., Any]) -> None:
    with pytest.raises(TypeError):
        build(social.label("User")())


def test_a_pattern_needs_a_graph() -> None:
    u = Label("User")()
    with pytest.raises(ValueError, match="no graph"):
        u[u]()


def test_an_unbound_pattern_runs_against_any_graph(social: Graph) -> None:
    u = Label("User")()
    assert u[{'n': count(u)}].run(social) == [{'n': 6}]


# --- the matcher against a brute-force oracle ---------------------------------------------


# _orientations(a-[e1]->b, "any") -> [("e1", "a", "b"), ("e1", "b", "a")]; a self-loop only once
def _orientations(edge: Edge, direction: str) -> list[tuple[str, str, str]]:
    """The ways a hop in `direction` can walk `edge`: (edge id, node at the hop's source, node at its target)."""
    forward, backward = (edge.id, edge.source, edge.target), (edge.id, edge.target, edge.source)
    match direction:
        case "out":                                 return [forward]
        case "in":                                  return [backward]
        case "any" if (edge.source == edge.target): return [forward]
        case _:                                     return [forward, backward]


# _assignment([("a", "out", "b")], [("e1", "n0", "n1")]) -> {"a": "n0", "b": "n1"}, or None if inconsistent
def _assignment(hops: list[tuple[str, str, str]], picked: tuple[tuple[str, str, str], ...]) -> dict[str, str] | None:
    """Bind each hop's variables to the nodes of its picked edge; None when a variable gets two nodes."""
    bound: dict[str, str] = {}
    consistent = all(bound.setdefault(a, source) == source and bound.setdefault(b, target) == target
                     for (a, _d, b), (_e, source, target) in zip(hops, picked))
    if (consistent): return bound
    else:            return None


# brute_force(g, [("a", "out", "b")], simple=False) -> (["a", "b"], [("n0", "n1", "e1"), ...])
def brute_force(graph: Graph, hops: list[tuple[str, str, str]],
                simple: bool) -> tuple[list[str], list[tuple[str, ...]]]:
    """Every assignment of (edge, orientation) to hops, checked directly against the definition."""
    names = sorted({name for a, _d, b in hops for name in (a, b)})
    # For each hop, every (edge, orientation) it could take
    options = [[way for edge in graph.edges("R") for way in _orientations(edge, direction)]
               for _a, direction, _b in hops]

    # Each edge at most once; then each variable one node; with `simple`, each node at most once
    picks = [picked for picked in itertools.product(*options) if len({e for e, _s, _t in picked}) == len(picked)]
    assignments = [(picked, _assignment(hops, picked)) for picked in picks]
    found = [(picked, bound) for picked, bound in assignments if bound is not None]
    if (simple): found = [(picked, bound) for picked, bound in found if len(set(bound.values())) == len(bound)]
    return names, sorted(tuple(bound[n] for n in names) + tuple(e for e, _s, _t in picked) for picked, bound in found)


# _hop(x, "out", y, r) -> x[r:](y)
def _hop(x: NodeVar, direction: str, y: NodeVar, rel: Rel) -> Pattern:
    match direction:
        case "out": return x[rel:](y)
        case "in":  return x[:rel](y)
        case _:     return x[rel](y)


SHAPES = [
    [("a", "out", "b")],
    [("a", "any", "b")],
    [("a", "out", "b"), ("b", "out", "c")],
    [("a", "any", "b"), ("b", "any", "c")],
    [("a", "out", "b"), ("c", "out", "b")],
    [("a", "out", "b"), ("a", "in", "c")],
    [("a", "out", "b"), ("b", "out", "c"), ("c", "out", "a")],
    [("a", "any", "b"), ("b", "out", "c"), ("c", "in", "a")],
    [("a", "out", "a")],
    [("a", "any", "a"), ("a", "any", "b")],
    [("a", "out", "b"), ("c", "out", "d")],
    [("a", "any", "b"), ("b", "any", "c"), ("c", "any", "d")],
]


@pytest.mark.parametrize("simple", [False, True])
@pytest.mark.parametrize("seed", range(8))
@pytest.mark.parametrize("shape", SHAPES, ids=str)
def test_matcher_agrees_with_brute_force(shape: list[tuple[str, str, str]], seed: int, simple: bool) -> None:
    # A random graph of up to 5 nodes and 8 R edges, the same for every `simple` at a given `seed`
    rng = random.Random(seed)
    g = Graph()
    nodes = [f"n{i}" for i in range(rng.randint(1, 5))]
    for node in nodes:                          g.add_node(node, "N")
    for _edge in range(rng.randint(0, 8)):      g.add_edge(rng.choice(nodes), "R", rng.choice(nodes))

    # Build the shape as a FIRE pattern, one fresh edge variable per hop
    names, expected = brute_force(g, shape, simple)
    variables = {name: g.label("N")(name) for name in names}
    rels = [Rel("R") for _hop_shape in shape]
    pattern = reduce(Pattern.__and__, [_hop(variables[a], d, variables[b], r) for (a, d, b), r in zip(shape, rels)])
    if (simple): pattern = pattern.simple()

    got = sorted(tuple(m[variables[n]].id for n in names) + tuple(m[r].id for r in rels) for m in pattern())
    assert got == expected, pattern


def test_simple_applies_inside_optional_parts() -> None:
    g = Graph()
    g.add_node("a", "N")
    g.add_node("b", "N")
    g.add_edge("a", "R", "b")
    g.add_edge("b", "R", "a")
    N = g.label("N")
    x, y, z = N(), N(), N()
    loose = x['R':](y)[+y['R':](z), x, z]()
    strict = x['R':](y).simple()[+y['R':](z), x, z]()
    assert [(a.id, c.id) for a, c in loose] == [("a", "a"), ("b", "b")]
    assert [(a.id, c) for a, c in strict] == [("a", None), ("b", None)]
