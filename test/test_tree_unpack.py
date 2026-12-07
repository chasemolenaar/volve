"""Tree unpacking: [*+tree] paths, [*-tree] leaves, and how they line up."""
import contextlib
import importlib
import io
import random

import pytest

from volve.earth import tree_unpack
from volve.earth.nest import MultiDimensional
from volve.earth.tree_unpack import Tree, star_minus, star_plus

SAMPLE = {"a": [], "b": {}, "c": [1, {"x": 2, "y": None}], "d": "text"}


def rebuild(paths, leaves):
    """Rebuild nested dicts/lists from [*+tree] and [*-tree]."""
    if paths == [()]:
        return leaves[0]
    root = {} if not isinstance(paths[0][0], int) else []
    for path, leaf in zip(paths, leaves):
        node = root
        for key, next_key in zip(path, path[1:]):
            if isinstance(node, list) and key == len(node):
                node.append([] if isinstance(next_key, int) else {})
            elif isinstance(node, dict) and key not in node:
                node[key] = [] if isinstance(next_key, int) else {}
            node = node[key]
        if isinstance(node, list):
            node.append(leaf)
        else:
            node[path[-1]] = leaf
    return root


def random_tree(rng, depth=0):
    """A random nested mix of lists, dicts and leaves, at most 4 levels deep."""
    kind = rng.random()
    if depth > 3 or kind < 0.3:
        return rng.choice([0, 1, "s", None, [], {}])
    if kind < 0.65:
        return [random_tree(rng, depth + 1) for _ in range(rng.randint(0, 3))]
    return {f"k{i}": random_tree(rng, depth + 1) for i in range(rng.randint(0, 3))}


def test_paths_and_leaves():
    tree = Tree(SAMPLE)
    assert [*+tree] == [("a",), ("b",), ("c", 0), ("c", 1, "x"), ("c", 1, "y"), ("d",)]
    assert [*-tree] == [[], {}, 1, 2, None, "text"]


def test_empty_containers_are_kept():
    assert star_plus({}) == [()] and star_minus({}) == [{}]
    assert star_plus({"a": []}) == [("a",)] and star_minus({"a": []}) == [[]]


def test_rebuild_from_paths_and_leaves():
    tree = Tree(SAMPLE)
    assert rebuild([*+tree], [*-tree]) == SAMPLE


@pytest.mark.parametrize("seed", range(50))
def test_rebuild_and_invariant_on_random_trees(seed):
    data = random_tree(random.Random(seed))
    paths, leaves = star_plus(data), star_minus(data)
    assert len(paths) == len(leaves)
    assert rebuild(paths, leaves) == data
    # data[*+data] === [*-data], with MultiDimensional doing the indexing
    assert MultiDimensional(data)[paths] == leaves


def test_deep_data_does_not_hit_recursion_limit():
    data = 1
    for _ in range(5000):
        data = {"k": data}
    assert star_plus(data) == [("k",) * 5000]
    assert star_minus(data) == [1]
    assert MultiDimensional(data)[("k",) * 5000] == 1


def test_prev_prefixes_paths():
    assert star_plus({"x": 1}, ["root"]) == [("root", "x")]


def test_plain_tree_cannot_be_unpacked():
    with pytest.raises(TypeError, match=r"\*\+tree"):
        [*Tree(SAMPLE)]


def test_import_prints_nothing():
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        importlib.reload(tree_unpack)
    assert buffer.getvalue() == ""


def test_tuples_are_walked_like_lists():
    data = {"t": (1, [2, ()])}
    assert [*+Tree(data)] == [("t", 0), ("t", 1, 0), ("t", 1, 1)]
    assert [*-Tree(data)] == [1, 2, ()]
    assert MultiDimensional(data)[[*+Tree(data)]] == [*-Tree(data)]


def test_tree_is_exported_from_volve():
    import volve
    assert volve.Tree is Tree and "Tree" in volve.__all__
    assert [*-volve.Tree({"a": [1]})] == [1]
