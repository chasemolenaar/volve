"""The friends-of-friends query from docs/ideas.py ("Finding User's Friends Who Share a Common Friend").

The Cypher being translated::

    MATCH (user:User {name: $userName})
    MATCH (user)-[:FRIENDS_WITH]-(friend)-[:FRIENDS_WITH]-(friendOfAFriend)
    WHERE friendOfAFriend <> user AND friendOfAFriend <> friend
    WITH DISTINCT user, friend, friendOfAFriend
    RETURN user.name AS User,
           collect(DISTINCT friend.name) AS Friends,
           collect(DISTINCT friendOfAFriend.name) AS FriendsOfFriends

The sketch closest to it (`common_friends` in ideas.py)::

    (user:=User)['FRIENDS_WITH'](friend:=User)['FRIENDS_WITH'](friendOfAFriend:=User)[
        (friendOfAFriend != user),
        (friendOfAFriend != friend),
        _['user'] := user['name'],
        _['friends'] := {*friend['name']},
        _['friendsOfAFriend'] := {*friendOfAFriend['name']},
    ]

Changes needed to make it run (reasons are tested in test_fire_syntax_questions.py):

* ``User`` -> ``User()``: a walrus binds the *same* object to every name, so the three
  variables would be indistinguishable. Calling the label makes a fresh variable.
* ``_['user'] := ...`` -> a dict: assigning to a subscript with ``:=`` is a SyntaxError.
* ``{*friend['name']}`` -> ``collect(friend['name'](_))``: ``*`` unpacks immediately, before
  any query has run. ``ref(_)`` is the sketches' own spelling of DISTINCT.
"""

from volve import Nom
from volve.fire import Graph, collect

_ = Nom()


def social_graph() -> Graph:
    """The users and friendships of the friends-of-friends sketch."""
    g = Graph()
    friends = [("alice", "bob"), ("alice", "carol"), ("bob", "carol"), ("bob", "dave"),
               ("carol", "dave"), ("carol", "erin"), ("erin", "frank")]
    for name in ["alice", "bob", "carol", "dave", "erin", "frank"]: g.add_node(name, "User", {"name": name.title()})
    for a, b in friends:                                             g.add_edge(a, "FRIENDS_WITH", b)
    return g


def test_two_hop_friends_of_friends() -> None:
    User = social_graph().label("User")

    query = (user := User())['FRIENDS_WITH'](friend := User())['FRIENDS_WITH'](friendOfAFriend := User())[
        user['name'] == 'Alice',
        friendOfAFriend != user,
        friendOfAFriend != friend,
        {
            'user': user['name'],
            'friends': collect(friend['name'](_)),
            'friendsOfAFriend': collect(friendOfAFriend['name'](_)),
        },
    ]

    [row] = query()
    assert row['user'] == 'Alice'
    assert sorted(row['friends']) == ['Bob', 'Carol']
    # Bob and Carol are friends of each other, so each is reachable in two hops.
    assert sorted(row['friendsOfAFriend']) == ['Bob', 'Carol', 'Dave', 'Erin']
