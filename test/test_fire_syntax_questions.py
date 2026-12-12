"""Every syntax question docs/ideas.py raises about graph queries, answered or refused.

``test_resolved_*`` shows the chosen behaviour. ``test_unresolved_*`` shows that the
sketch still does not run, and fails loudly instead of returning something wrong.
The same list is in docs/fire_doc.py.
"""

import pytest

from volve import Nom
from volve.fire import Graph, Label, Rel, collect, count

_ = Nom()


@pytest.fixture
def User(social: Graph) -> Label:
    """The User label of the social graph."""
    return social.label("User")


# --- sketches that cannot mean what they say in Python ------------------------------------


def test_resolved_walrus_on_a_label_aliases_one_object(User: Label) -> None:
    """`(user:=User)` binds the label itself, so every such name is the same object."""
    (user := User), (friend := User)
    assert user is friend


def test_resolved_the_verbatim_sketch_fails_loudly(User: Label) -> None:
    with pytest.raises(TypeError, match="not a variable"):
        (user := User)['FRIENDS_WITH'](friend := User)['FRIENDS_WITH'](friendOfAFriend := User)[
            (friendOfAFriend != user), (friendOfAFriend != friend)]


def test_resolved_a_bare_label_property_is_never_silently_matched(User: Label) -> None:
    with pytest.raises(ValueError, match="does not bind"):
        User['FRIENDS_WITH'](User)[User['name']]()


def test_resolved_bare_labels_are_fine_for_anonymous_nodes(User: Label) -> None:
    a = User[{'name': 'Erin'}]
    assert a['FRIENDS_WITH':](User)[count()]() == [(1,)]


def test_resolved_an_unbound_last_variable_is_a_name_error(User: Label) -> None:
    """The task's example leaves `friendOfAFriend` undefined."""
    with pytest.raises(NameError):
        eval("(user:=User())['FRIENDS_WITH'](friend:=User())['FRIENDS_WITH'](friendOfAFriend)", {"User": User})


@pytest.mark.parametrize("source", [
    "q[_['user'] := user['name']]",
    "q[_.user := user.name]",
    "q[a['total'] := x]",
])
def test_resolved_walrus_cannot_name_a_column(source: str) -> None:
    with pytest.raises(SyntaxError):
        compile(source, "<sketch>", "eval")


# --- direction ----------------------------------------------------------------------------


def test_resolved_bidirectional_slice_is_indistinguishable_from_incoming() -> None:
    class Show:
        """Echoes whatever it is indexed with."""

        def __getitem__(self, item: object) -> object:
            return item

    assert Show()[:'R':] == Show()[:'R']


# --- DISTINCT, aggregates, collections ----------------------------------------------------


def test_resolved_underscore_means_distinct(User: Label) -> None:
    u, f = User(), User()
    pattern = u['FRIENDS_WITH':](f)
    assert len(pattern[u['name']]()) == 7
    assert len(pattern[u['name'](_)]()) == 4


def test_resolved_set_unpacking_is_replaced_by_collect(User: Label) -> None:
    u, f = User[{'name': 'Alice'}], User()
    with pytest.raises(TypeError, match="collect"):
        {*f['name']}
    assert u['FRIENDS_WITH':](f)[collect(f['name'])]() == [(['Bob', 'Carol'],)]


def test_resolved_builtin_sum_is_replaced_by_total(User: Label) -> None:
    with pytest.raises(TypeError, match="collect"):
        sum(User()['age'])


def test_resolved_len_is_replaced_by_count(User: Label) -> None:
    with pytest.raises(TypeError):
        len(User())


def test_resolved_group_by_is_implicit(User: Label) -> None:
    u, f = User(), User()
    rows = u['FRIENDS_WITH':](f)[u['name'], count(f)]()
    assert rows == [("Alice", 2), ("Bob", 2), ("Carol", 2), ("Erin", 1)]


# --- OPTIONAL and negation ----------------------------------------------------------------


def test_resolved_trailing_parentheses_mean_new_variable_not_optional(User: Label) -> None:
    u = User[{'name': 'Frank'}]
    assert u['FRIENDS_WITH':](User())[u['name']]() == []


def test_resolved_plus_pattern_is_optional_and_plus_property_is_ascending(User: Label) -> None:
    u, f = User[{'name': 'Frank'}], User()
    assert u[+u['FRIENDS_WITH':](f), u['name'], f, +u['name']]() == [("Frank", None)]


def test_resolved_tilde_pattern_is_not_exists(User: Label) -> None:
    """Line 4743: `~(keanu)['ACTED_IN']()['ACTED_IN'](cocoActors)`."""
    u = User()
    assert u[~(u)['FRIENDS_WITH':](), u['name'], +u['name']]() == [("Dave",), ("Frank",)]


def test_resolved_double_negative_comparison_is_written_out(User: Label) -> None:
    """Lines 4978 and 5013-5031 ask what `x != (a & b)` means. Variables cannot be combined."""
    a, b, c = User(), User(), User()
    with pytest.raises(TypeError, match="!="):
        c != (a & b)


def test_resolved_edge_variables(shop: Graph) -> None:
    """Line 4729 binds a relationship with `r:=`; use an explicit Rel."""
    c, line = shop.label("Customer")[{'companyName': 'Alfreds Futterkiste'}], Rel('ORDERS')
    query = c['PURCHASED':]()[line:]()[line['quantity'], +line['quantity']]
    assert query() == [(1,), (3,)]


def test_resolved_membership_is_a_set_or_a_filter_list(User: Label) -> None:
    """Lines 4387-4421 weigh five spellings of IN. A set on the right of == is used."""
    u = User()
    assert u[u['name'] == {'Bob', 'Erin'}, u['name']]() == [("Bob",), ("Erin",)]
    with pytest.raises(TypeError):
        u['name'] in ['Bob']


# --- still unresolved ---------------------------------------------------------------------


@pytest.mark.parametrize("sketch, error", [
    # variable-length and shortest paths (lines 4822-4836)
    ("u[...](v)", TypeError),
    ("u[*_](v)", TypeError),
    # dot access (lines 4955-4998)
    ("u.name == 'x'", AttributeError),
    ("User[_.name == 'x']", AttributeError),
    # `_` standing for "the current row" inside a projection (line 4721)
    ("u({'name': _['name']})", TypeError),
    # negated relationship type (line 4729)
    ("u[~_['R']](v)", TypeError),
    # `.uniq()` (line 4814)
    ("u['name'].uniq()", AttributeError),
    # one label unpacked into several variables (lines 4776, 4812)
    ("tuple(User[{'name': ['a', 'b']}])", TypeError),
    # filtering on an aggregate, Cypher's WITH ... WHERE (lines 4839-4847)
    ("u[count(v) > 10]", TypeError),
    # CREATE through the query syntax (lines 5034-5041)
    ("User('john')['knows':]('jane')", TypeError),
])
def test_unresolved_sketches_raise(User: Label, sketch: str, error: type[Exception]) -> None:
    scope = {"User": User, "u": User(), "v": User(), "_": _, "count": count}
    with pytest.raises(error):
        eval(sketch, scope)
