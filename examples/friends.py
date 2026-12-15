"""Friends of friends, written in FIRE."""

#%%
# Friends of friends, from the sketch in docs/ideas.py
# Run from the repository root: PYTHONPATH=src python examples/friends.py
from volve import Graph, Nom, collect

_ = Nom()

g = Graph()
users = [("alice", 34), ("bob", 27), ("carol", 41), ("dave", 19), ("erin", 52), ("frank", 30)]
friends = [("alice", "bob"), ("alice", "carol"), ("bob", "carol"), ("bob", "dave"),
           ("carol", "dave"), ("carol", "erin"), ("erin", "frank")]
for name, age in users: g.add_node(name, "User", {"name": name.title(), "age": age})
for a, b in friends:    g.add_edge(a, "FRIENDS_WITH", b)
User = g.label("User")
#%%
# Two hops: friends, and friends of friends
two_hops = (user := User())['FRIENDS_WITH'](friend := User())['FRIENDS_WITH'](friendOfAFriend := User())[
    user['name'] == 'Alice',
    friendOfAFriend != user,
    friendOfAFriend != friend,
    {
        'user': user['name'],
        'friends': collect(friend['name'](_)),
        'friendsOfAFriend': collect(friendOfAFriend['name'](_)),
    },
]
print(two_hops())
#%%
# Three hops: people aged 30 or more, reached without revisiting anyone
me = User[{'name': 'Alice'}]
a, b, c = User(), User(), User()
three_hops = (me['FRIENDS_WITH'](a)['FRIENDS_WITH'](b)['FRIENDS_WITH'](c)).simple()[
    c['age'] == (_ >= 30),
    {'name': c['name'](_), 'age': c['age']},
    +c['name'],
]
print(three_hops())
