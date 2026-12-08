"""Very deep data: lookups and tree walks take time linear in the depth.

Both used to copy the path at every level, which made 200k levels take
seconds (lookups) to nearly a minute (Tree). The time limits below are
loose, at about 20x the linear time, so they only catch that slowdown."""
import time

import pytest

from volve import MultiDimensional, Tree
from volve.earth.tree_unpack import star_plus

DEPTH = 200_000


def nested_lists(depth, leaf=0):
    """depth lists, each holding the next, with leaf in the innermost."""
    data = cur = [leaf]
    for _ in range(depth - 1):
        nxt = [leaf]
        cur[0] = nxt
        cur = nxt
    return data


@pytest.fixture(scope="module")
def deep():
    """DEPTH nested lists ending in 'end', built once for the module."""
    return nested_lists(DEPTH, leaf="end")


def timed(fn):
    """fn() and how many seconds it took."""
    start = time.perf_counter()
    result = fn()
    return result, time.perf_counter() - start


def test_a_deep_path_of_plain_keys(deep):
    value, seconds = timed(lambda: MultiDimensional(deep)[(0,) * DEPTH])
    assert value == "end"
    assert seconds < 10


def test_a_deep_path_missing_its_last_step(deep):
    assert MultiDimensional(deep)[(0,) * DEPTH + (0,)] is None


def test_a_deep_path_ending_in_a_slice_and_picks():
    data = nested_lists(5_000)
    leaf_list = [{"a": 1, "b": 2}, {"a": 3, "b": 4}]
    cur = data
    for _ in range(5_000 - 1):
        cur = cur[0]
    cur[0] = leaf_list
    path = (0,) * 5_000
    J = MultiDimensional(data)
    assert J[path + (slice(None), "a")] == [1, 3]
    assert J[path + (1, ["a", "b"])] == [3, 4]
    assert J[(path[:2500], path[2500:], 0, "b")] == 2  # spliced tuples


def test_tree_walk_of_deep_data(deep):
    (paths, leaves), seconds = timed(lambda: ([*+Tree(deep)], [*-Tree(deep)]))
    assert paths == [(0,) * DEPTH]
    assert leaves == ["end"]
    assert seconds < 10


def test_tree_paths_keep_their_prefix_and_order():
    data = {"a": [1, {"b": 2}], "c": [[]]}
    assert star_plus(data) == [("a", 0), ("a", 1, "b"), ("c", 0)]
    assert star_plus(data, ("root",)) == [("root", "a", 0), ("root", "a", 1, "b"), ("root", "c", 0)]


def test_paths_around_the_switch_to_linked_paths():
    # Branch at every level on both sides of the depth where paths stop being tuples
    data = leaf = {}
    for depth in range(150):
        leaf["x"] = depth
        leaf["next"] = {}
        leaf = leaf["next"]
    paths = [*+Tree(data)]
    assert paths == [("next",) * d + ("x",) for d in range(150)] + [("next",) * 150]
    assert MultiDimensional(data)[[*+Tree(data)]] == [*-Tree(data)]
    assert all(type(p) is tuple for p in paths)


def test_a_cycle_deep_down_names_its_path():
    data = nested_lists(1_000)
    cur = data
    for _ in range(999):
        cur = cur[0]
    cur[0] = data
    with pytest.raises(ValueError, match=r"at path \(0, 0, .*0\)"):
        [*+Tree(data)]
