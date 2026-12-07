"""Randomized tests: volve against small, obviously correct reference versions.

Each test builds a few hundred random inputs from a fixed seed, so runs are
repeatable, and checks volve's answer against a slow, simple reference written
in plain Python. A failure message shows the input, so it can be turned into a
regular test.
"""
import itertools
import operator
import random

import pytest

from volve import Agex, MultiDimensional, Nom, Pod, Tree, o
from volve.air.logex import And, Not, Or, Xor
from volve.earth.nest import _ as path

_ = Nom()
SEEDS = range(4)


# --- Agex ------------------------------------------------------------------

def ref_fits(pattern, data):
    """Whether data has the right length for pattern, with or without `...`."""
    fixed = sum(1 for p in pattern if p is not ...)
    return len(data) >= fixed if any(p is ... for p in pattern) else len(data) == len(pattern)


def ref_item(p, x):
    """One pattern element against one item; nested lists match recursively."""
    if isinstance(p, (list, tuple)):
        return isinstance(x, (list, tuple)) and ref_fits(p, x) and all(ref_match(p, x))
    return bool(p == x)


def ref_match(pattern, data):
    """Try every placement of the fixed pieces; keep the one with the most matches,
    and the leftmost of those (placements are generated in lexicographic order)."""
    if not any(p is ... for p in pattern):
        if len(pattern) != len(data):
            return [False] * len(data)
        return [ref_item(p, x) for p, x in zip(pattern, data)]
    pieces = [list(g) for wild, g in itertools.groupby(pattern, lambda p: p is ...) if not wild]
    if pattern[0] is ...:
        pieces.insert(0, [])
    if pattern[-1] is ...:
        pieces.append([])
    head, *middle, tail = pieces
    n = len(data)
    if sum(map(len, pieces)) > n:
        return [False] * n
    lo, hi = len(head), n - len(tail)

    def placements(i, pos):
        if i == len(middle):
            yield ()
            return
        for s in range(pos, hi - sum(map(len, middle[i:])) + 1):
            for rest in placements(i + 1, s + len(middle[i])):
                yield (s, *rest)

    best, best_result = -1, None
    for starts in placements(0, lo):
        result = [x is not None for x in data]
        for j, p in enumerate(head):
            result[j] = ref_item(p, data[j])
        for j, p in enumerate(tail):
            result[hi + j] = ref_item(p, data[hi + j])
        for s, piece in zip(starts, middle):
            for j, p in enumerate(piece):
                result[s + j] = ref_item(p, data[s + j])
        if sum(result) > best:
            best, best_result = sum(result), result
    return best_result


GT1 = _ > 1
A_OR_0 = (_ == "a") | (_ == 0)


def random_value(rng, depth=0):
    """A random item: a small value, or now and then a short list of them."""
    if depth < 2 and rng.random() < 0.15:
        return [random_value(rng, depth + 1) for _i in range(rng.randint(0, 3))]
    return rng.choice([0, 1, 2, None, "a", "ab", 2.0, True])


def random_pattern(rng, depth=0, maxlen=6):
    """A random Agex pattern, sometimes with nested sub-patterns."""
    def element():
        if depth < 2 and rng.random() < 0.12:
            return random_pattern(rng, depth + 1, maxlen=3)
        return rng.choice([0, 1, 2, None, "a", o, o, ..., ..., GT1, A_OR_0])
    return [element() for _i in range(rng.randint(0 if depth else 1, maxlen))]


@pytest.mark.parametrize("seed", SEEDS)
def test_agex_matches_reference(seed):
    rng = random.Random(seed)
    for _i in range(400):
        pattern = random_pattern(rng)
        data = [random_value(rng) for _j in range(rng.randint(0, 9))]
        case = f"Agex({pattern!r}) == {data!r}"
        eq, ne = Agex(pattern) == data, Agex(pattern) != data
        want = ref_match(pattern, data)
        assert eq() == want, case
        assert eq.fits == ref_fits(pattern, data), case
        assert bool(eq) == (ref_fits(pattern, data) and all(want)), case
        assert bool(ne) is not bool(eq), case
        assert (~~eq)() == eq() and bool(~~eq) == bool(eq), case
        assert (data == Agex(pattern))() == want, case          # reflected
        assert (Agex(pattern) == tuple(data))() == want, case   # tuples are sequences too
        assert (data in [Agex(pattern)]) == bool(eq), case


# --- Logex -----------------------------------------------------------------

LEAVES = [_ > 0, _ < 5, _ == 3, _ != 2, _ >= -1, _ <= 7]


def random_logex(rng, depth):
    """A random tree of &, |, ^ and ~ over LEAVES, at most depth levels deep."""
    if depth == 0 or rng.random() < 0.2:
        return rng.choice(LEAVES)
    k = rng.random()
    if k < 0.2:
        return ~random_logex(rng, depth - 1)
    a, b = random_logex(rng, depth - 1), random_logex(rng, depth - 1)
    return a & b if k < 0.5 else a | b if k < 0.8 else a ^ b


def ref_eval(node, value, calls):
    """Python's own all/any, so it also says which leaves get called."""
    if isinstance(node, And):
        return all(ref_eval(p, value, calls) for p in node._parts)
    if isinstance(node, Or):
        return any(ref_eval(p, value, calls) for p in node._parts)
    if isinstance(node, Xor):
        return sum(ref_eval(p, value, calls) for p in node._parts) % 2 == 1
    if isinstance(node, Not):
        return not ref_eval(node._inner, value, calls)
    calls.append(node)
    return node(value)


def binary_eval(node, value):
    """The two-child view (_left / _right) that FIRE reads."""
    if isinstance(node, And):
        return binary_eval(node._left, value) and binary_eval(node._right, value)
    if isinstance(node, Or):
        return binary_eval(node._left, value) or binary_eval(node._right, value)
    if isinstance(node, Xor):
        return binary_eval(node._left, value) != binary_eval(node._right, value)
    if isinstance(node, Not):
        return not binary_eval(node._inner, value)
    return node(value)


def ref_repr(node):
    """The repr a Logex tree should have, written recursively."""
    if isinstance(node, (And, Or, Xor)):
        return "(" + f" {node._symbol} ".join(ref_repr(p) for p in node._parts) + ")"
    if isinstance(node, Not):
        return "~" + ref_repr(node._inner)
    return repr(node)


@pytest.mark.parametrize("seed", SEEDS)
def test_logex_matches_reference(seed):
    rng = random.Random(100 + seed)
    for _i in range(300):
        tree = random_logex(rng, rng.randint(0, 6))
        case = ref_repr(tree)
        assert repr(tree) == case
        copy = tree.copy()
        for v in range(-3, 10):
            want = ref_eval(tree, v, [])
            assert tree(v) is want, (case, v)
            assert (v == tree) is want and (tree == v) is want, (case, v)
            assert (v != tree) is (not want), (case, v)
            assert copy(v) is want, (case, v)
            assert binary_eval(tree, v) == want, (case, v)
            assert (~tree)(v) is (not want), (case, v)


def with_spies(node, seen):
    """The same tree with every leaf wrapped in a Pod that records its calls."""
    if isinstance(node, (And, Or, Xor)):
        return type(node)(*[with_spies(p, seen) for p in node._parts])
    if isinstance(node, Not):
        return Not(with_spies(node._inner, seen))
    return Pod(lambda x, node=node: (seen.append(node), node(x))[1], repr(node))


@pytest.mark.parametrize("seed", SEEDS)
def test_logex_short_circuits_like_python(seed):
    rng = random.Random(200 + seed)
    for _i in range(100):
        tree = random_logex(rng, 4)
        for v in range(-1, 8):
            seen, want_calls = [], []
            with_spies(tree, seen)(v)
            ref_eval(tree, v, want_calls)
            assert len(seen) == len(want_calls), (ref_repr(tree), v)


# --- MultiDimensional and Tree --------------------------------------------

MISSING = object()


def random_json(rng, depth=0):
    """Random JSON-like data: dicts, lists and scalars, at most 4 levels deep."""
    c = rng.random()
    if depth < 4 and c < 0.3:
        return {rng.choice("abcd"): random_json(rng, depth + 1) for _i in range(rng.randint(0, 4))}
    if depth < 4 and c < 0.55:
        return [random_json(rng, depth + 1) for _i in range(rng.randint(0, 4))]
    return rng.choice([0, 1, 5, 10, -3, None, "s", "", True, 2.5])


def ref_get(data, keys):
    """Follow keys into data, or MISSING if a step isn't there."""
    for k in keys:
        if isinstance(data, (str, bytes)):
            return MISSING
        try:
            data = data[k]
        except (KeyError, IndexError, TypeError):
            return MISSING
    return data


def rebuild(paths, leaves, original):
    """Put the leaves back at their paths, to check that nothing was lost."""
    if paths == [()]:
        return leaves[0]
    root = {} if isinstance(original, dict) else []
    for keys, leaf in zip(paths, leaves):
        node = root
        for k, next_k in zip(keys, keys[1:]):
            if isinstance(node, list):
                node.extend([None] * (k + 1 - len(node)))
                if node[k] is None:
                    node[k] = [] if isinstance(next_k, int) else {}
                node = node[k]
            else:
                node = node.setdefault(k, [] if isinstance(next_k, int) else {})
        if isinstance(node, list):
            node.extend([None] * (keys[-1] + 1 - len(node)))
        node[keys[-1]] = leaf
    return root


FILTERS = [("a", operator.gt, 0), ("b", operator.eq, None), ("a", operator.ne, 5), ("c", operator.le, 1)]


def ref_filter_ok(element, key, op, x):
    """Whether element[key] exists and op(element[key], x) is true."""
    value = ref_get(element, (key,))
    if value is MISSING:
        return False
    try:
        return bool(op(value, x))
    except TypeError:
        return False


@pytest.mark.parametrize("seed", SEEDS)
def test_tree_paths_lead_to_leaves(seed):
    rng = random.Random(300 + seed)
    for _i in range(300):
        data = random_json(rng)
        J = MultiDimensional(data, missing=MISSING)
        paths, leaves = [*+Tree(data)], [*-Tree(data)]
        assert len(paths) == len(leaves), data
        assert J[paths] == leaves, data
        assert rebuild(paths, leaves, data) == data, data
        for keys, leaf in zip(paths, leaves):
            assert J[keys] == leaf == ref_get(data, keys), (data, keys)
            for i in range(len(keys) + 1):   # a tuple inside the path is spliced in
                assert J[keys[:i], keys[i:]] == leaf, (data, keys, i)


@pytest.mark.parametrize("seed", SEEDS)
def test_multidimensional_matches_reference(seed):
    rng = random.Random(400 + seed)
    for _i in range(300):
        data = random_json(rng)
        J = MultiDimensional(data, missing=MISSING)
        for _j in range(5):
            keys = tuple(rng.choice(["a", "b", "z", 0, 1, 5, -1]) for _k in range(rng.randint(1, 4)))
            got, want = J[keys], ref_get(data, keys)
            assert got is want or got == want, (data, keys)

        prefixes = [()] + [keys[:-1] for keys in [*+Tree(data)][:3]]
        for prefix in prefixes:
            node = ref_get(data, prefix)
            if not isinstance(node, (list, dict)):
                continue
            values = list(node.values()) if isinstance(node, dict) else node
            assert J[(*prefix, slice(None))] == values, (data, prefix)
            for key in ("a", 0):
                want = [ref_get(v, (key,)) for v in values]
                assert J[(*prefix, slice(None), key)] == want, (data, prefix, key)
            for key, op, x in FILTERS:
                cond = {operator.gt: path[key] > x, operator.eq: path[key] == x,
                        operator.ne: path[key] != x, operator.le: path[key] <= x}[op]
                # A list element is filtered inside; any other element is kept or dropped
                want = [[e for e in v if ref_filter_ok(e, key, op, x)] if isinstance(v, list) else v
                        for v in values if isinstance(v, list) or ref_filter_ok(v, key, op, x)]
                assert J[(*prefix, slice(None), cond)] == want, (data, prefix, key, op, x)
