"""Sample graphs shared by the FIRE tests."""

import pytest

from volve.fire import Graph


def make_social() -> Graph:
    """Six users; Frank has no age. FRIENDS_WITH edges form a few triangles."""
    g = Graph()
    for name, age in [("alice", 34), ("bob", 27), ("carol", 41), ("dave", 19), ("erin", 52), ("frank", None)]:
        g.add_node(name, "User", {"name": name.title(), "age": age})
    for a, b in [("alice", "bob"), ("alice", "carol"), ("bob", "carol"), ("bob", "dave"),
                 ("carol", "dave"), ("carol", "erin"), ("erin", "frank")]:
        g.add_edge(a, "FRIENDS_WITH", b)
    return g


def make_movies() -> Graph:
    """People who ACTED_IN movies, after the Neo4j movies example."""
    g = Graph()
    people = {"keanu": "Keanu Reeves", "carrie": "Carrie-Anne Moss", "hugo": "Hugo Weaving",
              "natalie": "Natalie Portman", "tom": "Tom Hanks", "meg": "Meg Ryan"}
    for key, name in people.items():
        g.add_node(key, "Person", {"name": name})
    for key, title in [("matrix", "The Matrix"), ("vendetta", "V for Vendetta"),
                       ("cloud", "Cloud Atlas"), ("mail", "You've Got Mail")]:
        g.add_node(key, "Movie", {"title": title})
    for person, movie in [("keanu", "matrix"), ("carrie", "matrix"), ("hugo", "matrix"),
                          ("hugo", "vendetta"), ("natalie", "vendetta"), ("hugo", "cloud"), ("tom", "cloud"),
                          ("tom", "mail"), ("meg", "mail")]:
        g.add_edge(person, "ACTED_IN", movie)
    return g


def make_shop() -> Graph:
    """Northwind-like: (Customer)-[:PURCHASED]->(Order)-[:ORDERS {unitPrice, quantity}]->(Product)."""
    g = Graph()
    for key, name in [("drachen", "Drachenblut Delikatessen"), ("alfki", "Alfreds Futterkiste"),
                      ("empty", "Nothing Bought Ltd")]:
        g.add_node(key, "Customer", {"companyName": name})
    for key, name in [("choc", "Chocolade"), ("tea", "Chai"), ("cheese", "Queso")]:
        g.add_node(key, "Product", {"productName": name})
    orders = {"o1": "drachen", "o2": "drachen", "o3": "alfki"}
    for order, customer in orders.items():
        g.add_node(order, "Order", {"orderDate": f"2026-0{order[1]}-15"})
        g.add_edge(customer, "PURCHASED", order)
    for order, product, price, quantity in [
        ("o1", "choc", 12, 10), ("o1", "tea", 18, 2), ("o2", "choc", 12, 5), ("o3", "choc", 10, 1),
        ("o3", "cheese", 21, 3),
    ]:
        g.add_edge(order, "ORDERS", product, {"unitPrice": price, "quantity": quantity})
    return g


@pytest.fixture
def social() -> Graph:
    """A fresh copy of make_social()."""
    return make_social()


@pytest.fixture
def movies() -> Graph:
    """A fresh copy of make_movies()."""
    return make_movies()


@pytest.fixture
def shop() -> Graph:
    """A fresh copy of make_shop()."""
    return make_shop()
