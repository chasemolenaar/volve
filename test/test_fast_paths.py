"""The fast paths (compiled Logex trees, plain-key walks in MultiDimensional)
must give the same answers as the general code they skip."""
import copy
import pickle

from volve import MultiDimensional, Nom, Pod
from volve.air.logex import _COMPILE_DEPTH, And, Not, Or, _evaluate
from volve.earth.nest import _ as path
from volve.earth.nest import _walk_keys

_ = Nom()


def test_compiled_logex_survives_pickle_and_copy_after_use():
    pattern = ((_ > 1) & ~(_ == 5)) | (_ < -10)
    assert pattern(3) and not pattern(5)   # the first call compiles and caches
    for clone in (pickle.loads(pickle.dumps(pattern)), copy.deepcopy(pattern), copy.copy(pattern)):
        assert [clone(v) for v in (3, 5, -20, 0)] == [True, False, True, False]


def test_trees_deeper_than_the_compile_limit_use_the_stack_evaluator():
    deep = _ > 0
    for i in range(_COMPILE_DEPTH * 5):
        deep = Not(deep) if i % 3 == 0 else (And(deep, _ < 100) if i % 3 == 1 else Or(deep, _ == -1))
    shallow = ((_ > 0) & ~(_ == 3)) ^ (_ < 10)
    for tree in (deep, shallow):
        for v in (-1, 0, 3, 5, 500):
            assert tree(v) is _evaluate(tree, v), v   # no RecursionError, same answer


def test_compiled_tree_short_circuits_and_calls_custom_leaves():
    calls = []
    spy = Pod(lambda v: calls.append(v) or True, "spy")
    assert ((_ > 0) & spy)(-1) is False and calls == []
    assert ((_ > 0) | spy)(1) is True and calls == []
    assert ((_ > 0) ^ spy)(1) is False and calls == [1]   # xor needs every part


def test_plain_key_walk_matches_the_general_walk():
    data = [{"a": {"b": 1}, "s": "text"}, {"a": {}}, {"a": None}, "leaf", [5, 6], {True: "t"}]
    marker = object()
    J = MultiDimensional(data, missing=marker)
    assert J[:, "a", "b"] == [1, marker, marker, marker, marker, marker]
    assert J[:, "s", 0] == [marker] * 6            # strings are leaves on the fast path too
    assert J[:, 0] == [marker, marker, marker, marker, 5, marker]
    assert J[:, True] == [marker] * 4 + [6, "t"]   # a bool key takes the general path; [5, 6][True] is 6
    for item in data:
        for keys in [("a",), ("a", "b"), ("s", 0), (0,), (1,), (-1,), ("zz", "a"), ()]:
            fast, general = _walk_keys(item, keys), J._get(item, keys)
            assert fast is general or fast == general, (item, keys)
    assert J[path["a", "b"] == 1, "s"] == ["text"]


def test_junction_subclass_can_extend_call_with_super():
    class Negated(And):
        def __call__(self, value):
            return not super().__call__(value)

    pattern = Negated(_ > 0, _ < 5)
    assert [pattern(v) for v in (1, 9)] == [False, True]
    assert [(pattern | (_ == 100))(v) for v in (1, 9, 100)] == [False, True, True]  # as a leaf
    assert [Not(pattern)(v) for v in (1, 9)] == [True, False]


def test_filter_pickled_without_the_fast_path_flag_still_works():
    old = path["a"] > 1
    del old.__dict__["_plain"]   # what a filter pickled before the flag existed looks like
    assert MultiDimensional([{"a": 2}, {"a": 0}])[old] == [{"a": 2}]
