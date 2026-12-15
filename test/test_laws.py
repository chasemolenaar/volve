"""Laws: identities that hold for every tree."""

from functools import reduce
from operator import getitem

import pytest

from volve.earth.nest import MultiDimensional
from volve.earth.tree_unpack import Tree

Paths = list[tuple[object, ...]]

# (data, [*+data], [*-data])
TREES = [
    ({}, [()], [{}]),
    ([], [()], [[]]),
    (5, [()], [5]),
    ({"a": None}, [("a",)], [None]),
    ({"a": []}, [("a",)], [[]]),
    ({"a": [1, 2]}, [("a", 0), ("a", 1)], [1, 2]),
    ({"a": {"b": 5}, "c": {}}, [("a", "b"), ("c",)], [5, {}]),
    ([[], [{}], 0], [(0,), (1, 0), (2,)], [[], {}, 0]),
    (
        {"employees": [{"salary": 100_000, "name": "John"}, {"salary": 120_000, "name": "Will"}]},
        [("employees", 0, "salary"), ("employees", 0, "name"), ("employees", 1, "salary"), ("employees", 1, "name")],
        [100_000, "John", 120_000, "Will"],
    ),
]
each_tree = pytest.mark.parametrize("data, paths, leaves", TREES, ids=[repr(tree[0])[:30] for tree in TREES])


@each_tree
def test_unpacking_gives_paths_and_leaves(data: object, paths: Paths, leaves: list[object]) -> None:
    assert [*+Tree(data)] == paths
    assert [*-Tree(data)] == leaves


@each_tree
def test_indexing_by_every_path_gives_every_leaf(data: object, paths: Paths, leaves: list[object]) -> None:
    # data[[*+data]] === [*-data]
    assert MultiDimensional(data)[[*+Tree(data)]] == [*-Tree(data)]


@each_tree
def test_the_empty_path_is_the_identity(data: object, paths: Paths, leaves: list[object]) -> None:
    # data[()] === data
    assert MultiDimensional(data)[()] == data


@each_tree
def test_a_path_is_successive_indexing(data: object, paths: Paths, leaves: list[object]) -> None:
    # data[a, b, c] === data[a][b][c]
    tree = MultiDimensional(data)
    assert all(tree[path] == reduce(getitem, path, data) for path in paths)


@each_tree
def test_nested_tuples_flatten_to_one_path(data: object, paths: Paths, leaves: list[object]) -> None:
    # data[(a, b), (c, d)] === data[a, b, c, d], wherever the path is split
    tree = MultiDimensional(data)
    splits = [((path[:i], path[i:]), leaf) for path, leaf in zip(paths, leaves) for i in range(len(path) + 1)]
    assert all(tree[split] == leaf for split, leaf in splits)
    assert all(tree[(split,)] == leaf for split, leaf in splits)
    assert all(tree[[split]] == [leaf] for split, leaf in splits)


def test_flattening_works_with_slices_and_lists() -> None:
    tree = MultiDimensional({"a": {"b": [{"c": 1, "d": 2}, {"c": 3, "d": 4}]}})
    assert tree[("a", "b"), (slice(None), "c")] == [1, 3]
    assert tree[("a", "b"), (1, ["c", "d"])] == [3, 4]


def test_a_stored_tuple_key_is_still_found() -> None:
    assert MultiDimensional({("a", "b"): 1})[("a", "b"),] == 1
    assert MultiDimensional({("a", "b"): {"c": 1}})[("a", "b"), "c"] == 1


def test_an_optional_step_inside_a_nested_path_gives_none() -> None:
    # {x} is an optional step, like JavaScript's ?.: a missing key gives None instead of raising
    assert MultiDimensional({"a": {"b": 5}})[("a", {"x"}), ("y",)] is None
    assert MultiDimensional({"a": {"b": 5}})[("a", {"b"}), ()] == 5
