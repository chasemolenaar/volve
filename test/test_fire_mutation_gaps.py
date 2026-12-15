"""Behaviour that mutation testing (mutmut) showed no other test pinned down."""

from collections.abc import Callable
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import pytest

from volve import Nom
from volve.fire import Graph, Label, NodeVar, Pattern, Rel, RelType, count, greatest, least, total
from volve.fire.values import arithmetic, plain

_ = Nom()


def names(rows: list[Any]) -> list[object]:
    """The sorted first column of the rows."""
    return sorted(row[0] for row in rows)


@pytest.fixture
def people() -> Graph:
    """Four users, Fay with no age; A -> B -> C and C -> A."""
    g = Graph()
    ages = [("ann", 30), ("bob", 20), ("cy", 40), ("fay", None)]
    for key, age in ages:                                        g.add_node(key, "User", {"name": key, "age": age})
    for a, b in [("ann", "bob"), ("bob", "cy"), ("cy", "ann")]:  g.add_edge(a, "R", b)
    return g


# --- graph ----------------------------------------------------------------------------------


@pytest.mark.parametrize("bad", ["", 5])
def test_names_must_be_non_empty_strings(bad: object) -> None:
    g = Graph()
    with pytest.raises(TypeError, match="a node id"):
        g.add_node(bad, "T")
    g.add_node("a", "T")
    with pytest.raises(TypeError, match="a label"):
        g.add_node("b", [bad])
    with pytest.raises(TypeError, match="a property key"):
        g.add_node("c", "T", {bad: 1})
    with pytest.raises(TypeError, match="an edge type"):
        g.add_edge("a", bad, "a")
    with pytest.raises(TypeError, match="an edge id"):
        g.add_edge("a", "R", "a", id=bad)


def test_none_properties_are_dropped_without_dropping_the_rest() -> None:
    g = Graph()
    assert dict(g.add_node("a", "T", {"x": None, "y": 1}).properties) == {"y": 1}


def test_decimal_nan_is_refused_and_finite_decimals_are_kept() -> None:
    g = Graph()
    with pytest.raises(ValueError, match="NaN"):
        g.add_node("a", "T", {"d": Decimal("NaN")})
    assert g.add_node("b", "T", {"d": Decimal("1.5")})["d"] == Decimal("1.5")


def build(edge_props: dict[str, object] | None = None) -> Graph:
    """Two nodes a and b with one R edge e, which has these properties."""
    g = Graph()
    g.add_node("a", "T", {"x": 1})
    g.add_node("b", "T")
    g.add_edge("a", "R", "b", edge_props, id="e")
    return g


def test_node_edge_and_graph_equality() -> None:
    one, two = build(), build()
    assert one == two and one.node("a") == two.node("a") and one.edge("e") == two.edge("e")
    assert hash(one.node("a")) == hash(two.node("a")) and hash(one.edge("e")) == hash(two.edge("e"))
    assert one.node("a") != one.node("b") and one.node("a") != "a" and one.edge("e") != "e"
    assert one != build({"w": 1}) and one.edge("e") != build({"w": 1}).edge("e")
    assert one != 5
    other = Graph()
    other.add_node("a", "U", {"x": 1})
    assert other.node("a") != one.node("a")
    renamed = build()
    renamed.add_edge("a", "R", "b", id="f")
    assert renamed.edge("f") != one.edge("e")
    retyped = Graph()
    retyped.add_node("a", "T", {"x": 1})
    retyped.add_node("b", "T")
    retyped.add_edge("b", "R", "a", id="e")
    assert retyped.edge("e") != one.edge("e")
    assert one.edge("e")["w"] is None and build({"w": 1}).edge("e")["w"] == 1


def test_generated_node_ids_skip_taken_ones() -> None:
    g = Graph()
    assert g.create_node("T").id == "n1"
    g.add_node("n2", "T")
    assert [g.create_node("T").id, g.create_node("T").id] == ["n3", "n4"]
    h = Graph()
    h.add_node("n1", "T")
    assert h.create_node("T").id == "n2"


def test_edges_of_an_unknown_type_is_empty() -> None:
    assert build().edges("MISSING") == []


# --- matching -------------------------------------------------------------------------------


@pytest.fixture
def mixed() -> Graph:
    """Nodes with different labels, to check that hops keep labels apart."""
    g = Graph()
    g.add_node("a", "A", {"name": "a"})
    g.add_node("b", "B", {"name": "b"})
    g.add_node("c", "C", {"name": "c"})
    g.add_node("b2", "B", {"name": "b2"})
    g.add_edge("a", "R", "b")
    g.add_edge("a", "R", "c")
    g.add_edge("c", "R", "b2")
    return g


def test_a_hop_target_keeps_its_label(mixed: Graph) -> None:
    A, B = mixed.label("A"), mixed.label("B")
    x = A()
    assert names(x['R':](B())[x['name']]()) == ["a"]
    assert names(x['R':](y := B())[y['name']]()) == ["b"]
    assert names(x['R':](B)[x['name']]()) == ["a"]
    assert names(A['R':](y := NodeVar())[y['name']]()) == ["b", "c"]


def test_an_incoming_hop_matched_from_its_target(mixed: Graph) -> None:
    # Only one B is reached from an A, so the search starts at y and walks the hop backwards.
    A, B = mixed.label("A"), mixed.label("B")
    x, y = A(), B[{'name': 'b'}]
    assert names(y[:'R'](x)[x['name']]()) == ["a"]
    assert names(x['R':](y)[x['name']]()) == ["a"]


def test_exists_honours_simple(people: Graph) -> None:
    User = people.label("User")
    x, y, z = User(), User(), User()
    # x -> y -> z with z == x exists only through the cycle when nodes may repeat.
    loop = x['R':](y)['R':](z)['R':](x)
    assert names(x[loop.exists(), x['name']]()) == ["ann", "bob", "cy"]
    assert names(x[x['R':](y)['R':](User())['R':](x).simple().exists(), x['name']]()) == ["ann", "bob", "cy"]
    two = Graph()
    for key in "ab": two.add_node(key, "N", {"name": key})
    two.add_edge("a", "R", "b")
    two.add_edge("b", "R", "a")
    N = two.label("N")
    p, q = N(), N()
    back = p['R':](q)['R':](N())
    assert names(p[back.exists(), p['name']]()) == ["a", "b"]
    assert names(p[back.simple().exists(), p['name']]()) == []


def test_an_exists_condition_can_use_an_outer_variable(people: Graph) -> None:
    User = people.label("User")
    x, w, v = User(), User(), User()
    older = User()['R':](v)[v['age'] > w['age']].exists()
    rows = x['R':](w)[older, w['name']]()
    # Hop targets are bob (20), cy (40) and ann (30); someone older than w is reached by an edge.
    assert names(rows) == ["ann", "bob"]


# --- conditions -----------------------------------------------------------------------------


def test_comparison_operators(people: Graph) -> None:
    User = people.label("User")
    x = User()
    assert names(x[x['age'] <= 30, x['name']]()) == ["ann", "bob"]
    assert names(x[x['age'] >= 30, x['name']]()) == ["ann", "cy"]


def test_reflected_and_subtracting_arithmetic(people: Graph) -> None:
    User = people.label("User")
    x = User()
    q = x[x['name'] == 'bob', 1 + x['age'], 100 - x['age'], x['age'] - 5, 2 * x['age'], 100 / x['age']]
    assert q() == [(21, 80, 15, 40, 5.0)]


def test_arithmetic_rejects_an_unknown_operator() -> None:
    with pytest.raises(ValueError, match="unknown operator"):
        arithmetic("%", 1, 2)


@pytest.mark.parametrize("left, right", [(1, "a"), ("a", 1), (None, 1), (1, None)])
def test_arithmetic_on_a_non_number_is_unknown(left: object, right: object) -> None:
    assert arithmetic("+", left, right) is None


def test_arithmetic_mixes_decimals_and_floats_as_floats() -> None:
    assert arithmetic("+", Decimal("1.5"), 1.0) == 2.5 and type(arithmetic("+", 1.0, Decimal("1"))) is float
    assert arithmetic("-", 5, 3) == 2 and arithmetic("*", Decimal("2"), 3) == Decimal("6")


def test_three_valued_and_or(people: Graph) -> None:
    User = people.label("User")
    x = User()
    # fay's age is unknown: unknown & true is unknown, so fay is not kept.
    assert names(x[(x['age'] > 25) & (x['name'] == 'fay'), x['name']]()) == []
    assert names(x[(x['name'] == 'fay') & (x['age'] > 25), x['name']]()) == []
    # unknown | false is unknown, and so is its negation.
    assert names(x[~((x['age'] > 25) | (x['name'] == 'zed')), x['name']]()) == ["bob"]
    assert names(x[~((x['name'] == 'zed') | (x['age'] > 25)), x['name']]()) == ["bob"]


def test_pods_combined_with_or_and_not(people: Graph) -> None:
    User = people.label("User")
    x = User()
    assert names(x[x['age'] == ((_ < 25) | (_ > 35)), x['name']]()) == ["bob", "cy"]
    assert names(x[x['age'] == ~(_ > 25), x['name']]()) == ["bob"]
    assert names(x[x['age'] != (_ > 25), x['name']]()) == ["bob"]


def test_not_equal_none_means_bound(people: Graph) -> None:
    User = people.label("User")
    x = User()
    assert names(x[x['age'] != None, x['name']]()) == ["ann", "bob", "cy"]  # noqa: E711
    assert names(x[x['age'] == None, x['name']]()) == ["fay"]  # noqa: E711


def test_none_and_membership_need_a_property(people: Graph) -> None:
    User = people.label("User")
    x = User()
    with pytest.raises(TypeError, match="== / != None"):
        x['age'] + 1 == None  # noqa: E711
    with pytest.raises(TypeError, match="membership"):
        x['age'] + 1 == {1, 2}
    with pytest.raises(TypeError, match="membership"):
        x['age'] < {1, 2}


def test_a_condition_joined_to_a_pattern(people: Graph) -> None:
    User = people.label("User")
    x, y = User(), User()
    joined = (x['age'] > 25) & x['R':](y)
    assert isinstance(joined, Pattern)
    assert names(joined[x['name']]()) == ["ann", "cy"]


def test_conditions_and_expressions_have_no_truth_value(people: Graph) -> None:
    x = people.label("User")()
    with pytest.raises(TypeError, match="a query expression has no truth value"):
        bool(x['age'])
    with pytest.raises(TypeError, match="a condition has no truth value"):
        bool(x['age'] > 1)


def test_conditions_can_be_called_and_copied(people: Graph) -> None:
    x = people.label("User")()
    condition = x['age'] > 25
    assert condition({x: people.node("ann")}) is True
    assert condition({x: people.node("bob")}) is False
    assert condition({x: people.node("fay")}) is False
    copied = condition.copy()
    assert copied is not condition and copied({x: people.node("ann")}) is True


# --- aggregates and ordering ----------------------------------------------------------------


def numbers(*values: object) -> Label:
    """The label of a graph with one N node per value, stored as property v."""
    g = Graph()
    for i, value in enumerate(values): g.add_node(f"n{i}", "N", {"v": value})
    return g.label("N")


def test_float_totals_are_exact_and_integer_totals_stay_integers() -> None:
    x = numbers(*[0.1] * 10)()  # plain sum() gives 0.9999999999999999
    assert x[total(x['v'])]() == [(1.0,)]
    y = numbers(1, 2, 3)()
    [(result,)] = y[total(y['v'])]()
    assert result == 6 and type(result) is int


def test_least_and_greatest_need_values_of_one_kind() -> None:
    x = numbers(1, "a")()
    with pytest.raises(TypeError, match="greatest"):
        x[greatest(x['v'])]()
    with pytest.raises(TypeError, match="least"):
        x[least(x['v'])]()


def test_least_and_greatest_of_nodes_order_by_id(people: Graph) -> None:
    User = people.label("User")
    x = User()
    [(lowest, highest)] = x[least(x), greatest(x)]()
    assert (lowest.id, highest.id) == ("ann", "fay")


def test_aggregates_reject_non_expressions_by_name() -> None:
    with pytest.raises(TypeError, match=r"^count\(\) takes"):
        count(5)
    with pytest.raises(TypeError, match=r"^total\(\) takes"):
        total(5)


def test_an_aggregate_must_use_bound_variables(people: Graph) -> None:
    User = people.label("User")
    x, z = User(), User()
    with pytest.raises(ValueError, match="does not bind"):
        x[count(z['age'])]()


def test_ordering_by_an_aggregate_that_is_not_selected(people: Graph) -> None:
    User = people.label("User")
    x, y = User(), User()
    people.add_edge("ann", "R", "cy")
    rows = x['R':](y)[{'name': x['name']}, -count(y), +x['name']]()
    assert rows == [{'name': 'ann'}, {'name': 'bob'}, {'name': 'cy'}]
    rows = x['R':](y)[{'name': x['name']}, +count(y), +x['name']]()
    assert rows == [{'name': 'bob'}, {'name': 'cy'}, {'name': 'ann'}]


def test_ordering_by_one_of_two_similar_aggregates() -> None:
    g = Graph()
    for key, a, b in [("p", 1, 9), ("q", 5, 1)]: g.add_node(key, "N", {"name": key, "a": a, "b": b})
    x = g.label("N")()
    rows = x[{'name': x['name'], 'a': total(x['a'])}, -total(x['b'])]()
    assert [row['name'] for row in rows] == ["p", "q"]


def test_ordering_without_a_selection(people: Graph) -> None:
    User = people.label("User")
    x = User()
    assert [match[x].id for match in x[x['age'] != None, -x['age']]()] == ["cy", "ann", "bob"]  # noqa: E711


@pytest.mark.parametrize("columns", [
    lambda x, y: (x['name'], -y['name']),
    lambda x, y: (x, -y),
    lambda x, y: (x['age'] + 1, -(x['age'] + 2)),
    lambda x, y: (x['age'] + 1, -(y['age'] + 1)),
    lambda x, y: (x['age'] + 1, -(x['age'] + y['age'])),
    lambda x, y: (1 + x['age'], -(2 + x['age'])),
])
def test_distinct_ordering_must_use_selected_expressions(people: Graph, columns: Callable[..., Any]) -> None:
    User = people.label("User")
    x, y = User(), User()
    with pytest.raises(ValueError, match="order by a selected expression"):
        x['R':](y)[columns(x, y)].distinct()()


def test_distinct_ordering_by_a_selected_expression(people: Graph) -> None:
    User = people.label("User")
    x, y = User(), User()
    assert x['R':](y)[x['age'] + 1, -(x['age'] + 1)].distinct()() == [(41,), (31,), (21,)]


def test_order_keys_unwrap_distinct(people: Graph) -> None:
    x = people.label("User")()
    rows = x[x['age'] != None, x['age'](_), -x['age'](_)]()  # noqa: E711
    assert rows == [(40,), (30,), (20,)]


@pytest.mark.parametrize("build", [lambda x: count(x) + 1, lambda x: 1 + count(x)])
def test_arithmetic_over_aggregates_is_refused(people: Graph, build: Callable[..., Any]) -> None:
    x = people.label("User")()
    with pytest.raises(TypeError, match="cannot be used in arithmetic"):
        build(x)


# --- pattern building -----------------------------------------------------------------------


def test_names_and_reprs() -> None:
    User = Label("User")
    KNOWS, FRIENDS = RelType("KNOWS"), RelType("FRIENDS")
    assert repr(User("u")) == "u" and repr(User()) == "User()" and repr(NodeVar()) == "()"
    assert repr(KNOWS("k")) == "k" and repr(Rel("R", name="r")) == "r" and repr(KNOWS()) == "Rel('KNOWS')"
    assert repr(KNOWS | "FRIENDS") == "KNOWS | FRIENDS" and (KNOWS | "FRIENDS")._types == ("KNOWS", "FRIENDS")
    assert repr(~KNOWS) == "~KNOWS" and repr(~(KNOWS | FRIENDS)) == "~(KNOWS | FRIENDS)"
    x, y = User("x"), User("y")
    assert repr(x['R':](y)) == "Pattern((x)-[R]->(y))"
    assert repr(x[:'R'](y)) == "Pattern((x)<-[R]-(y))"
    assert repr(x['A' | KNOWS](y)) == "Pattern((x)-[A|KNOWS]-(y))"
    assert repr(Pattern.starting_at(x)) == "Pattern((x))"


@pytest.mark.parametrize("make", [lambda: RelType(), lambda: RelType(""), lambda: RelType(5), lambda: RelType("A", 5),
                                  lambda: Rel(""), lambda: Rel(5)])
def test_edge_types_must_be_non_empty_strings(make: Callable[..., Any]) -> None:
    with pytest.raises(TypeError, match="relationship type"):
        make()


def test_label_starts_hops_from_its_own_nodes(mixed: Graph) -> None:
    A, B = mixed.label("A"), mixed.label("B")
    y = NodeVar()
    assert names(A[[RelType("R")]:](y)[y['name']]()) == ["b", "c"]
    assert names(B['R':](y)[y['name']]()) == []


def test_parallel_edge_lists_need_dicts_of_dicts(people: Graph) -> None:
    x = people.label("User")()
    with pytest.raises(TypeError, match="projection dict"):
        x[[{'KNOWS': 5}]]
    with pytest.raises(TypeError, match="projection dict"):
        x[[{5: {}}]]


@pytest.mark.parametrize("item", [slice("A", "B"), slice("A", None, 2)])
def test_a_hop_slice_names_one_relationship(people: Graph, item: object) -> None:
    with pytest.raises(TypeError, match="cannot name two relationships"):
        people.label("User")()[item]


def test_incomplete_hop_names_the_relationship(people: Graph) -> None:
    with pytest.raises(TypeError, match="the hop 'R' needs a target"):
        iter(people.label("User")()['R':])


def test_ply_after_an_optional_stem(people: Graph) -> None:
    User = people.label("User")
    x, y, z = User(), User(), User()
    rows = x[(+x['R':]) >> y, x['name'], y['name']]()
    assert sorted(rows, key=repr) == [("ann", "bob"), ("bob", "cy"), ("cy", "ann"), ("fay", None)]
    rows = x[(+x['R':]) >> y['R':] >> z, x['name'], z['name']]()
    assert sorted(rows, key=repr) == [("ann", "cy"), ("bob", "ann"), ("cy", "bob"), ("fay", None)]


def test_an_optional_part_can_take_conditions_when_called(people: Graph) -> None:
    User = people.label("User")
    x, y = User(), User()
    rows = x[(+x['R':](y))(y['age'] > 25), x['name'], y['name']]()
    assert sorted(rows, key=repr) == [("ann", None), ("bob", "cy"), ("cy", "ann"), ("fay", None)]


def test_labels_from_two_graphs_cannot_mix(people: Graph) -> None:
    other = Graph()
    with pytest.raises(ValueError, match="different graphs"):
        people.label("User")()['R':](other.label("User")())


def test_a_pattern_finds_its_graph_through_any_label(people: Graph) -> None:
    User = people.label("User")
    y = User()
    assert names(NodeVar()['R':](y)[y['name']]()) == ["ann", "bob", "cy"]
    x = NodeVar(Label("User"))
    assert sorted(x[+x['R':](y), y['name']](), key=repr) == [("ann",), ("bob",), ("cy",), (None,)]


@pytest.mark.parametrize("finish", [lambda p, x: p[1:], lambda p, x: p[:1], lambda p, x: p[+x['age']],
                                    lambda p, x: p[x['name']]])
def test_projected_patterns_cannot_be_joined_or_made_optional(people: Graph, finish: Callable[..., Any]) -> None:
    User = people.label("User")
    x, y = User(), User()
    done = finish(x['R':](y), x)
    with pytest.raises(TypeError, match="before selecting"):
        done & x['R':](User())
    with pytest.raises(TypeError, match="can only have hops and conditions"):
        x[+done]


def test_select_and_order_by_methods(people: Graph) -> None:
    User = people.label("User")
    x = User()
    query = Pattern.starting_at(x).where(x['age'] != None).select({'n': x['name']}).order_by(x['age'])  # noqa: E711
    assert query() == [{'n': 'bob'}, {'n': 'ann'}, {'n': 'cy'}]
    assert Pattern.starting_at(x).where(x['age'] != None).select(x['name']).order_by(-x['age'])() == [  # noqa: E711
        ('cy',), ('ann',), ('bob',)]
    with pytest.raises(TypeError, match="cannot select"):
        Pattern.starting_at(x).select(5)


def test_slices(people: Graph) -> None:
    x = people.label("User")()
    p = x[+x['name'], x['name']]
    assert p[3:2]() == [] and p[1:3]() == [("bob",), ("cy",)] and p[2:]() == [("cy",), ("fay",)]
    with pytest.raises(TypeError, match="already limited"):
        p[1:][:2]
    with pytest.raises(TypeError, match="non-negative integers"):
        p[1.5:]
    with pytest.raises(TypeError, match="non-negative integers"):
        p[-1:]


@pytest.mark.parametrize("item, message", [({}, "projection dict"), ({'a': 5}, "projection dict"),
                                           ({5: None}, "projection dict")])
def test_bad_projections(people: Graph, item: object, message: str) -> None:
    with pytest.raises(TypeError, match=message):
        people.label("User")()[item]


def test_query_items_that_are_not_conditions(people: Graph) -> None:
    User = people.label("User")
    x = User()
    hop = x['R':](User())
    with pytest.raises(TypeError, match="bare label"):
        hop[User]
    with pytest.raises(TypeError, match=r"\+pattern for optional"):
        hop[x['R':](User())]
    with pytest.raises(TypeError, match="plain True/False"):
        hop[True]


def test_label_equality_raises(people: Graph) -> None:
    User = people.label("User")
    with pytest.raises(TypeError, match="bare label"):
        User == User()


def test_an_edge_variable_cannot_be_shared_by_joined_patterns(people: Graph) -> None:
    User = people.label("User")
    r = Rel("R")
    with pytest.raises(ValueError, match="only one hop"):
        User()[r:](User()) & User()[r:](User())


@pytest.mark.parametrize("combine", [
    lambda x, z: (x['age'] > 1) & (z['age'] > 1),
    lambda x, z: (z['age'] > 1) & (x['age'] > 1),
    lambda x, z: (x['age'] > 1) | (z['age'] > 1),
    lambda x, z: (z['age'] > 1) | (x['age'] > 1),
])
@pytest.mark.parametrize("wrap", [lambda c: c, lambda c: ~c])
def test_unbound_variables_are_found_inside_compound_conditions(people: Graph, wrap: Callable[..., Any],
                                                                combine: Callable[..., Any]) -> None:
    User = people.label("User")
    x, z = User(), User()
    with pytest.raises(ValueError, match=r"uses \(?User\(\)"):
        x[wrap(combine(x, z))]()


def test_unbound_variables_are_found_in_optional_parts_and_exists(people: Graph) -> None:
    User = people.label("User")
    x, y, z = User(), User(), User()
    with pytest.raises(ValueError, match="does not bind"):
        x[+x['R':](y)[z['age'] > 1]]()
    with pytest.raises(ValueError, match="does not bind"):
        x[x['R':](y)[z['age'] > 1].exists()]()
    with pytest.raises(ValueError, match="does not bind"):
        x[x['name'], z['name']]()


def test_unbound_error_names_the_expression_and_variables(people: Graph) -> None:
    User = people.label("User")
    x, z = User("x"), User("z")
    with pytest.raises(ValueError, match=r"z\['name'\] uses z, which"):
        x[x['name'], z['name']]()


def test_an_exists_condition_may_use_variables_its_own_pattern_binds(people: Graph) -> None:
    User = people.label("User")
    x = User()
    y = User()
    inner = User()['R':](y)[y['age'] > 25]
    assert names(x[inner.exists(), x['name']]()) == ["ann", "bob", "cy", "fay"]
    deeper = User()['R':](y)[User()['R':](y).exists()]
    assert names(x[deeper.exists(), x['name']]()) == ["ann", "bob", "cy", "fay"]


@pytest.mark.parametrize("combine", [
    lambda x, reuse: (x['age'] > 1) & reuse,
    lambda x, reuse: reuse & (x['age'] > 1),
    lambda x, reuse: ~reuse,
])
def test_edge_variables_cannot_be_reused_in_exists_under_and_or_not(people: Graph,
                                                                   combine: Callable[..., Any]) -> None:
    User = people.label("User")
    x, y = User(), User()
    r = Rel("R")
    reuse = x[r:](User()).exists()
    with pytest.raises(ValueError, match="only one hop"):
        x[r:](y)[combine(x, reuse)]()


# --- values ---------------------------------------------------------------------------------


class Day(date):
    """A date subclass."""


class Moment(datetime):
    """A datetime subclass."""


def test_date_and_datetime_subclasses_keep_their_value() -> None:
    stored = plain(Day(2020, 1, 2))
    assert type(stored) is date and stored == date(2020, 1, 2)
    moment = plain(Moment(2020, 1, 2, 3, 4, 5, 6))
    assert type(moment) is datetime and moment == datetime(2020, 1, 2, 3, 4, 5, 6)
    assert plain(date(2020, 1, 2)) == date(2020, 1, 2)


def test_pandas_timestamps_keep_their_value() -> None:
    pandas = pytest.importorskip("pandas")
    assert plain(pandas.Timestamp("2020-01-02 03:04:05.000006")) == datetime(2020, 1, 2, 3, 4, 5, 6)


def test_subclasses_of_int_float_and_decimal_keep_their_value() -> None:
    class Big(int):
        """An int subclass whose __int__ lies."""
        def __int__(self) -> int:
            return 0

    class Real(float):
        """A float subclass."""

    class Exact(Decimal):
        """A Decimal subclass."""

    assert plain(Big(7)) == 7 and type(plain(Big(7))) is int
    assert plain(Real(1.5)) == 1.5 and type(plain(Real(1.5))) is float
    assert plain(Exact("2.5")) == Decimal("2.5") and type(plain(Exact("2.5"))) is Decimal


def test_objects_with_a_dtype_are_only_unwrapped_when_they_come_from_numpy() -> None:
    class Fake:
        """Has a dtype like a NumPy scalar, but is not one."""
        dtype = type("D", (), {"kind": "i", "itemsize": 8})()

    fake = Fake()
    assert plain(fake) is fake


def test_collected_lists_are_distinct_by_their_items_and_order_by_them() -> None:
    from volve.fire import collect
    g = Graph()
    groups = [("a", "g1", 1), ("b", "g1", 2), ("c", "g2", 1), ("d", "g2", 3), ("e", "g3", 1), ("f", "g3", 2)]
    for key, group, value in groups: g.add_node(key, "N", {"g": group, "v": value})
    x = g.label("N")()
    by_list = x[{'g': x['g']}, +collect(x['v']), +x['g']]()
    assert [row['g'] for row in by_list] == ["g1", "g3", "g2"]
    rows = x[{'g': x['g'], 'vs': collect(x['v'])}].distinct()()
    assert sorted(rows, key=repr) == [{'g': 'g1', 'vs': [1, 2]}, {'g': 'g2', 'vs': [1, 3]}, {'g': 'g3', 'vs': [1, 2]}]


def test_nulls_sort_last_ascending_and_first_descending(people: Graph) -> None:
    x = people.label("User")()
    assert [n for (n,) in x[x['name'], +x['age']]()] == ["bob", "ann", "cy", "fay"]
    assert [n for (n,) in x[x['name'], -x['age']]()] == ["fay", "cy", "ann", "bob"]


# --- second mutmut pass ---------------------------------------------------------------------


def test_matches_iterate_and_print_their_bindings(people: Graph) -> None:
    User = people.label("User")
    x, y = User("x"), User("y")
    [match] = x['R':](y)[x['name'] == 'ann']()
    keys = list(match)
    assert len(keys) == len(match) == 3 and keys[0] is x and keys[1] is y and isinstance(keys[2], Rel)
    assert repr(match) == "Match(x: 'ann', y: 'bob', Rel('R'): 'e1')"
    [lonely] = x[x['name'] == 'fay', +x['R':](y)]()
    assert repr(lonely) == "Match(x: 'fay', y: None, Rel('R'): None)"


def test_totals_mixing_decimals_and_floats() -> None:
    x = numbers(Decimal("1.5"), 0.5)()
    assert x[total(x['v'])]() == [(2.0,)]


def test_ordering_by_an_optional_node_puts_missing_ones_last(people: Graph) -> None:
    User = people.label("User")
    x, y = User(), User()
    query = Pattern.starting_at(x).optional(x['R':](y)).select({'x': x['name']})
    assert [row['x'] for row in query.order_by(y)()] == ["cy", "ann", "bob", "fay"]
    assert [row['x'] for row in query.order_by(-y)()] == ["fay", "bob", "ann", "cy"]


def test_joining_keeps_both_sides(people: Graph) -> None:
    User = people.label("User")
    x, y, z, w = User(), User(), User(), User()
    left, right = x['R':](y), y['R':](z)[z['age'] > 25]
    joined = left & right
    assert names(joined[x['name']]()) == ["ann", "bob"]  # cy -> ann -> bob fails z's age
    assert names((left & right)['R':](w)[w['name']]()) == ["ann", "bob"]
    assert (left & right.distinct()).is_distinct and (left.distinct() & right).is_distinct
    assert (left & right.simple()).is_simple and (left.simple() & right).is_simple
    with_optional = Pattern.starting_at(x) & Pattern.starting_at(x).optional(x['R':](y))
    assert len(with_optional.optionals) == 1
    unbound = NodeVar()
    assert names((Pattern.starting_at(unbound) & x['R':](y))[y['name']]()) == sorted(names(x['R':](y)[y['name']]()) * 4)
    assert names((x['R':](y) & Pattern.starting_at(unbound))[y['name']]()) == sorted(names(x['R':](y)[y['name']]()) * 4)


def test_an_optional_part_without_a_graph(people: Graph) -> None:
    User = people.label("User")
    x = User()
    z, w = NodeVar(), NodeVar()
    rows = x[x['name'] == 'ann', +z['R':](w), w['name']]()
    assert sorted(rows, key=repr) == [("ann",), ("bob",), ("cy",)]


def test_a_label_takes_a_parallel_edge_list(mixed: Graph) -> None:
    A = mixed.label("A")
    y = NodeVar()
    assert names(A[[RelType("R")]](y)[y['name']]()) == ["b", "c"]


def test_a_compound_condition_waits_for_the_variables_on_both_sides(people: Graph) -> None:
    User = people.label("User")
    x, y = User(), User()
    rows = x['R':](y)[(y['age'] > 25) & (x['age'] > 0), x['name']]()
    assert names(rows) == ["bob", "cy"]
    rows = x['R':](y)[(y['age'] > 25) | (x['name'] == 'zed'), x['name']]()
    assert names(rows) == ["bob", "cy"]


def test_a_nested_exists_keeps_track_of_an_outer_variable(people: Graph) -> None:
    User = people.label("User")
    x, w = User(), User()
    reaches_w_from_ann = User[{'name': 'ann'}]['R':](w).exists()
    outer = User()['R':](User())[reaches_w_from_ann].exists()
    assert names(x['R':](w)[outer, w['name']]()) == ["bob"]
