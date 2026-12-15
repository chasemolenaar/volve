"""Multihop and join sketches from docs/ideas.py, made executable.

Each test quotes the Cypher and the sketch, then lists every change needed to run it.
Line numbers refer to docs/ideas.py. The reasons for the recurring changes are
tested in test_fire_syntax_questions.py.
"""

from volve import Nom
from volve.fire import Graph, Pattern, Rel, collect, count, total

_ = Nom()


def test_friends_of_friends_excluding_immediate_friends(social: Graph) -> None:
    """The Cypher's *comment* asks to exclude immediate friends (line 4931); its WHERE does not.

    The WHERE clause only excludes the friend on the current path (see
    test_fire_foaf.py). Excluding every immediate friend needs "not exists".
    """
    User = social.label("User")
    user, friend, friendOfAFriend = User[{'name': 'Alice'}], User(), User()

    match = user['FRIENDS_WITH'](friend)['FRIENDS_WITH'](friendOfAFriend)
    where = (friendOfAFriend != user) & ~user['FRIENDS_WITH'](friendOfAFriend)
    query = match[where][friendOfAFriend['name'](_), +friendOfAFriend['name']]

    assert query() == [("Dave",), ("Erin",)]


def test_three_hops(social: Graph) -> None:
    User = social.label("User")
    me, a, b, c = User[{'name': 'Alice'}], User(), User(), User()
    query = me['FRIENDS_WITH'](a)['FRIENDS_WITH'](b)['FRIENDS_WITH'](c)

    assert query.simple()[c['name'](_), +c['name']]() == [
        ("Bob",), ("Carol",), ("Dave",), ("Erin",), ("Frank",)]


def test_match_where_select_runs_as_written(social: Graph) -> None:
    """Lines 4938-4945: ``match[where][*select]`` is valid once ``select`` holds columns."""
    User = social.label("User")
    user = User[{'name': 'Alice'}]
    friend, friendOfAFriend = User(), User()
    match = (user)['FRIENDS_WITH'](friend)['FRIENDS_WITH'](friendOfAFriend)
    where = (friendOfAFriend != user) & (friendOfAFriend != friend)
    select = [{'User': user['name'], 'Friends': collect(friend['name'](_))}]

    assert match[where][*select]() == [{'User': 'Alice', 'Friends': ['Bob', 'Carol']}]


def test_optional_match_counting_friends(social: Graph) -> None:
    """Lines 4895-4924 and 5050-5064::

        OPTIONAL MATCH (user:User)-[:FRIENDS_WITH]-(friend:User)
        WHERE user.Id = 1234
        RETURN user, count(friend) AS number_of_friends

        (user:=User)['FRIENDS_WITH'](friend:=User)[(user['Id'] == 1234), user,
                                                   _['number_of_friends'] := len(friend)]

    Changes: ``User()``; a dict for the columns; ``count`` for ``len`` (``len()`` must
    return a number immediately); the optional hop is marked with ``+``, so a user
    without friends still comes back with 0.
    """
    social.add_node("gina", "User", {"name": "Gina", "Id": 1234})
    User = social.label("User")

    query = (user := User())[
        user['Id'] == 1234,
        +user['FRIENDS_WITH'](friend := User()),
        {'user': user, 'number_of_friends': count(friend)},
    ]

    assert query() == [{'user': social.node("gina"), 'number_of_friends': 0}]


def test_chocolade_buyers(shop: Graph) -> None:
    """Lines 5079-5093::

        MATCH (p:Product {productName:'Chocolade'})<-[:ORDERS]-(:Order)<-[:PURCHASED]-(c:Customer)
        RETURN DISTINCT c.companyName;

        (Product[{'productName': 'Chocolade'}])[:'ORDERS'](Order)[:'PURCHASED'](c:=Customer)[c['companyName'](_)]

    Change: ``c:=Customer()``. Everything else runs exactly as written.
    """
    Product, Order, Customer = (shop.label(name) for name in ("Product", "Order", "Customer"))

    chocolade = Product[{'productName': 'Chocolade'}]
    query = chocolade[:'ORDERS'](Order)[:'PURCHASED'](c := Customer())[c['companyName'](_)]

    assert sorted(query()) == [("Alfreds Futterkiste",), ("Drachenblut Delikatessen",)]


def totals_query(shop: Graph, companies: str | list[str]) -> Pattern:
    """Lines 5131-5146::

        MATCH (c:Customer {companyName:'Drachenblut Delikatessen'})
        OPTIONAL MATCH (c)-[:PURCHASED]->(:Order)-[o:ORDERS]->(p:Product)
        RETURN p.productName, toInteger(sum(o.unitPrice * o.quantity)) AS totalPrice

        (c:=Customer[{'companyName': 'Drachenblut Delikatessen'}])['PURCHASED':](o:=Order())['ORDERS':](p:=Product())[[
           p['productName'],
           _['totalPrice'] := sum(o['unitPrice'] * o['quantity'])
        ]]

    Changes: OPTIONAL is marked ``+`` (the sketch asks "how do we represent OPTIONAL?",
    and its trailing-``()`` idea is taken by "new variable"). The price and quantity live
    on the ORDERS *edge* (Cypher's ``o``), while the sketch binds ``o`` to the Order
    node, so an edge variable ``Rel('ORDERS')`` is needed. ``total`` instead of the
    builtin ``sum``, which would try to iterate immediately. A dict names the columns.
    No ``toInteger``: the stored values are already numbers.
    """
    Customer, Order, Product = (shop.label(name) for name in ("Customer", "Order", "Product"))
    c = Customer[{'companyName': companies}]
    line = Rel('ORDERS')
    return c[
        +c['PURCHASED':](Order)[line:](p := Product()),
        {'company': c['companyName'], 'productName': p['productName'],
         'totalPrice': total(line['unitPrice'] * line['quantity'])},
        +c['companyName'], +p['productName'],
    ]


def test_northwind_totals_per_product(shop: Graph) -> None:
    assert totals_query(shop, 'Drachenblut Delikatessen')() == [
        {'company': 'Drachenblut Delikatessen', 'productName': 'Chai', 'totalPrice': 36},
        {'company': 'Drachenblut Delikatessen', 'productName': 'Chocolade', 'totalPrice': 180},
    ]


def test_northwind_totals_keep_a_customer_without_orders(shop: Graph) -> None:
    assert totals_query(shop, 'Nothing Bought Ltd')() == [
        {'company': 'Nothing Bought Ltd', 'productName': None, 'totalPrice': 0}]


def test_northwind_scales_to_several_companies(shop: Graph) -> None:
    """Line 5143: a list in a filter means "one of"."""
    rows = totals_query(shop, ['Alfreds Futterkiste', 'Nothing Bought Ltd'])()
    assert [(r['company'], r['productName'], r['totalPrice']) for r in rows] == [
        ('Alfreds Futterkiste', 'Chocolade', 10),
        ('Alfreds Futterkiste', 'Queso', 63),
        ('Nothing Bought Ltd', None, 0),
    ]


def test_co_actors_of_both(movies: Graph) -> None:
    """Lines 4808-4817::

        MATCH (:Person {name: 'Keanu Reeves'})-[:ACTED_IN]->(:Movie)<-[:ACTED_IN]-(coActor:Person),
          (coActor)-[:ACTED_IN]->(:Movie)<-[:ACTED_IN]-(:Person {name:'Tom Hanks'})
        RETURN DISTINCT coActor.name AS coActor

        keanu, tom = Person[{'name': ['Keanu Reeves', 'Tom Hanks']}]
        match = (keanu)['ACTED_IN':](Movie)[:'ACTED_IN'](coActor:=Person)
                & (coActor)['ACTED_IN':](Movie)[:'ACTED_IN'](tom)
        match({'coActor': coActor['name'].uniq()})

    Changes: two filtered variables instead of unpacking one label into two names;
    ``Person()``; ``x(_)`` for ``.uniq()``; and ``match(...)`` builds the query, so a
    final ``()`` runs it.
    """
    Person, Movie = movies.label("Person"), movies.label("Movie")
    keanu, tom = Person[{'name': 'Keanu Reeves'}], Person[{'name': 'Tom Hanks'}]

    match = (keanu)['ACTED_IN':](Movie)[:'ACTED_IN'](coActor := Person()) \
        & (coActor)['ACTED_IN':](Movie)[:'ACTED_IN'](tom)

    assert match({'coActor': coActor['name'](_)})() == [{'coActor': 'Hugo Weaving'}]


def test_co_co_actor_recommendations(movies: Graph) -> None:
    """Lines 4733-4781::

        MATCH (keanu:Person {name:'Keanu Reeves'})-[:ACTED_IN]->(m:Movie)<-[:ACTED_IN]-(coActors:Person),
          (coActors:Person)-[:ACTED_IN]->(m2:Movie)<-[:ACTED_IN]-(cocoActors:Person)
        WHERE NOT (keanu)-[:ACTED_IN]->()<-[:ACTED_IN]-(cocoActors) AND keanu <> cocoActors
        RETURN cocoActors.name AS recommended, count(cocoActors) AS strength
        ORDER BY strength DESC LIMIT 7

    Changes: separate ``Movie`` and ``Person()`` variables; arrows follow the legend at
    line 4749 (lines 4767-4769 point the other way and contradict it); the ``films |=``
    block becomes a dict, ``-count(...)`` and ``[:7]``.
    """
    movies.add_edge("carrie", "ACTED_IN", "cloud")  # gives Tom Hanks two routes
    Person, Movie = movies.label("Person"), movies.label("Movie")
    keanu = Person[{'name': 'Keanu Reeves'}]
    coActors, cocoActors = Person(), Person()

    films = (keanu['ACTED_IN':](Movie)[:'ACTED_IN'](coActors)
             & coActors['ACTED_IN':](Movie)[:'ACTED_IN'](cocoActors)
             & ~(keanu)['ACTED_IN':]()[:'ACTED_IN'](cocoActors)
             & (keanu != cocoActors))
    query = films[{'recommended': cocoActors['name'], 'strength': count(cocoActors)}, -count(cocoActors)][:7]

    assert query() == [{'recommended': 'Tom Hanks', 'strength': 2},
                       {'recommended': 'Natalie Portman', 'strength': 1}]


def test_name_and_born(movies: Graph) -> None:
    """Lines 4714-4721: ``Person[{...}]`` filters; calling the result projects."""
    Person = movies.label("Person")
    keanu = Person[{'name': 'Keanu Reeves'}]

    assert keanu({'name': keanu['name'], 'born': keanu['born']})() == [{'name': 'Keanu Reeves', 'born': None}]


def test_born_filter_order_limit() -> None:
    """Lines 5044-5046::

        MATCH (p:Person) WHERE p.born < 1990 RETURN p.name, p.born ORDER BY p.born DESC LIMIT 5
        (p:=Person)[p.born > 1990][[p.name, p.born, -p.born]][:5]

    Changes: ``p['born']`` (attribute access is not supported) and ``<`` to match the
    Cypher; the sketch has it backwards. The double brackets and ``[:5]`` work.
    """
    g = Graph()
    births = [1980, 1985, 1992, 1971, 1964, 1999, 1988, 1950]
    for i, born in enumerate(births): g.add_node(f"p{i}", "Person", {"name": f"P{born}", "born": born})
    Person = g.label("Person")

    query = (p := Person())[p['born'] < 1990][[p['name'], p['born'], -p['born']]][:5]

    assert query() == [("P1988", 1988), ("P1985", 1985), ("P1980", 1980), ("P1971", 1971), ("P1964", 1964)]
