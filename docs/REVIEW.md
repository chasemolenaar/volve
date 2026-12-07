# Review of volve `dev`

This page explains how the `dev` branch was evaluated and why the accompanying pull request changes what it changes. It also collects the recommended improvements, with their status. The bug fixes themselves are listed in the pull request description, not here.

- **Reviewed:** `dev` at `3b4f943` ("Added Path (*+) and Leaf (*-) unpacking operators"), including #4.
- **How:**
  - Read all source, docs, examples and tests.
  - Reproduced each suspected problem with a small script before changing anything.
  - Re-ran the script after the fixes.
  - Wrote the pytest suite described below.
- **Python:** the suite passes on 3.11, 3.12, 3.13 and 3.14 (run locally; CI is in #10, see [CI](#6-add-ci-separate-pr)).

## What volve does today

volve writes queries as plain Python expressions. Its one rule: **`==` means "matches this pattern"**, not object equality (use `is` for identity).

```python
from volve import Nom, Agex, o, MultiDimensional
from volve.earth.nest import _ as path        # the tree-indexing placeholder

_ = Nom()
adult = (18 <= _) & (_ < 65)                  # logical pattern (Logex)
30 == adult                                   # True

Agex([1, ..., 7]) == [1, 2, 3, 7]             # array pattern: o = one item, ... = a run
                                              # -> [True, True, True, True]

J = MultiDimensional(events)                  # tree queries over nested JSON
J['item', :, 'method', path['request', 'auth', 'value'] >= 100, 'name']
                                              # -> [['Beta', 'Gamma'], []]
```

`docs/specs.py` groups query styles into four "elements". Two exist so far:

| Element | Idea | Code |
|---|---|---|
| AIR | logical / pattern matching (Prolog, Egison, regex) | `src/volve/air/`: `Logex`, `Pod`, `Nom`, `Agex`, `o` |
| EARTH | tree / path indexing (JMESPath) | `src/volve/earth/`: `MultiDimensional`, `IndexPath`, `tree_unpack` |
| FIRE | graph (Cypher) | not started |
| WATER | relational (SQL, pandas) | not started |

## How the pieces fit together

**Logex trees.** `_ > 2` builds a `Pod`, a leaf that wraps a comparison. `&`, `|`, `^` and `~` build `And`, `Or`, `Xor` and `Not` nodes. `value == pattern` calls the tree on the value.

Python can't overload `and`, `or`, `not` or chained comparisons. So a `Logex` refuses to be used as a bool: `18 < _ < 65` raises instead of silently dropping the lower bound.

Chains of the same junction are flattened, so `a & b & c` is one `And` with three parts. Evaluating it is a loop, not recursion, so chains of thousands of conditions work.

**Agex matching.** A pattern splits on `...` into three parts:
- a fixed **head**;
- **middle** pieces that can slide;
- a fixed **tail**.

The matcher places the middle pieces to maximize the number of items that match, choosing the leftmost placement on ties. Every item not covered by a piece belongs to a `...`, which matches any non-`None` item.

The result is an `AgexResult`: one bool per item, where `bool(result)` means "every item matched". The search is a dynamic program:

```
best_i(pos) = max over start s ≥ pos of  (wild[s] − wild[pos]) + score_i(s) + best_{i+1}(s + len_i)
```

Here `wild[s]` counts the non-`None` items before `s`. The `−wild[pos]` term doesn't depend on `s`, so a single right-to-left pass with a running maximum computes every `pos` at once. That makes the cost O(items × pattern length) instead of cubic. 3,000 items went from 5.7 s to under 0.01 s.

**MultiDimensional.** An index tuple is applied one step at a time:

| Step | Meaning |
|---|---|
| `'key'` / `0` | look up; a missing one becomes `missing` (default `None`). Strings are leaves. |
| `:` / `1:` | fan out over a list (or a dict's values); the rest of the tuple applies to each item |
| `['a', ('b', 'c')]` | parallel picks; a tuple is a deep path |
| `path['k']` | deep index along that path |
| `path['k'] >= 5` | filter: on a list keep matching elements; on one value keep or drop it |

Internally, a missing value is a private marker, distinct from a stored `None`, and filters never match it. It only turns into `missing` in the output.

**tree_unpack.** `[*+tree]` lists every path from the root to a leaf, and `[*-tree]` lists the leaves in the same order. So `MultiDimensional(data)[[*+tree]] == [*-tree]`. `Tree` is exported from `volve`: `from volve import Tree`. Empty dicts and lists count as leaves, so the two lists are enough to rebuild the data.

## Design decisions in the pull request

These are judgment calls. Each is easy to revisit.

| Decision | Why |
|---|---|
| `Agex == …` always returns an `AgexResult`, a subclass of `Agex` | Keeps your design ("comparison returns Agex", call it for a list) while making `if pattern == items:` and `items in [pattern]` work. A shape mismatch gives all-`False` with `result.fits == False` instead of a bare `False`, so the type is always the same. |
| `bool(AgexResult)` = fits and every item matched | Matches how people read `if pattern == data:`. |
| `pattern != items` negates item by item, and as a bool means "not a full match" | The item list mirrors `==` (numpy-style), and `if pattern != items:` is always `not (pattern == items)`, as Python readers expect. |
| `&` / `|` / `^` return `NotImplemented` for non-`Logex` operands | `(_ > 1) & 5` fails when it's written, not later when it's tested. Returning `NotImplemented` (not raising) leaves room for future types to define `__rand__`. |
| Only `Nom`'s built-in comparisons treat incomparable values as "no match" | `'a' == (_ < 5)` is `False`, but an error inside a hand-written `Pod` closure still surfaces. |
| Missing keys stay lenient (`None`) | `examples/nest.py` relies on it, and your tests run that file. `MultiDimensional(data, missing=sentinel)` lets you tell missing apart from a stored `None`. See [open questions](#open-questions). |
| Strings are leaves, in `MultiDimensional` and in `Agex` | Indexing into `'Alpha'` returning `'A'` was never intended in the docs, and it made `:` fan out over characters. `Agex` treats strings the same way at every level; match characters with `Agex(...) == list(word)`. |
| Anything that isn't a sequence never fits an `Agex` | `Agex([1]) == 5` (or a dict, or an iterator) gives an empty `AgexResult` with `fits == False`, not a bare `False`. |
| A filter can compare two fields | `_['spent'] > _['budget']` looks both paths up in the same element. Before, it silently matched nothing. |
| numpy and pandas values work without being dependencies | `array == Agex(...)` and `series == Agex(...)` defer to Agex (`__array_ufunc__ = None`, `__pandas_priority__`), Agex reads sequences by position, nested arrays match nested patterns, `pd.NA` is no match, and `MultiDimensional` slices and filters arrays and Series. DataFrames are not walked (iterating one gives column names); tables are WATER's job. Comparing a whole array in a filter raises with a hint to use `.contains()`. |
| One rule for "what is a sequence" (`volve/_sequence.py`), shared by AIR and EARTH | Lists, tuples, ranges, deques, arrays and Series are sequences; strings, any `Mapping`, sets, 0-d arrays and DataFrames are not. Before, `Agex` and `MultiDimensional` each had their own check, and `MappingProxyType` / `UserDict` were treated as lists of keys. |
| `Agex(...)` needs a list of pattern items | `Agex('ab')` silently became `['a', 'b']` and `Agex({'a': 1})` became `['a']`. Both now raise; use `Agex(list('ab'))`. |
| `[*+tree]` on data that contains itself raises `ValueError` | It looped forever, using more and more memory. A subtree shared by two branches is still fine. |
| Patterns can be copied and pickled, and `o` stays a singleton | So they can be sent to `multiprocessing` workers. `NomPod` pickles by operator and operand. |
| `_ == _` (or `_ < (_ > 1)`) raises | Comparing two patterns silently matched nothing. |
| A filter inside parallel picks raises | Picks keep their positions, so a filter there can't drop anything. Filter first, then pick: `J[:, _['b'] > 2, ['a', 'b']]`. Making it a computed column (`True`/`False`) is an option for later. |
| A filter on a single dict keeps or drops the dict | `examples/nest.py` filters `auth` dicts this way. To filter a dict's values, slice first: `G[:, _['score'] > 10]`. |
| `o == [list]` unchanged (one `True`) | `docs/oh_matching.py` shows a per-element result. But `o` is also the single-item wildcard inside `Agex`, where a list would break counting and truthiness. Left for you to decide. |
| `tree_unpack.py` demo moved under `if __name__ == "__main__":` | Importing it no longer prints, and the cell still runs interactively. |

## Recommended improvements

| # | Improvement | Status |
|---|---|---|
| 1 | Decide what an `Agex` result means as a bool | **Done in this PR** |
| 2 | Validate junction operands; avoid deep recursion in `Logex` | **Done in this PR** |
| 3 | Make the wildcard matcher fast | **Done in this PR** |
| 4 | Distinguish missing from `None`; settle strict vs. lenient keys; treat strings as leaves | **Mostly done**: strict vs. lenient is open |
| 5 | Clean up `tree_unpack.py` | **Done in this PR** |
| 6 | Add CI | **Separate PR:** #10 |
| 7 | Fix packaging | **Done in this PR** |
| 8 | Move scratch files out of the package; remove `eval` | **Mostly done**: moved to `notebooks/`; `eval` is still in them |
| 9 | Give `_` one meaning | Open |

### 1. Agex result truthiness (done)
Before, an `Agex` result with `o` in it counted as true even when nothing matched, so `if Agex([1, o]) == [9, 2]:` passed and `[9, 2] in [Agex([1, o])]` was `True`. (Without `o` or `...`, `dev` fell back to identity and gave `False`.) `AgexResult.__bool__` now checks for a full match. See the first two decisions above.

### 2. Logex operands and recursion (done)
- Non-`Logex` operands are rejected when the pattern is built.
- `And`, `Or` and `Xor` hold a flat tuple of parts, and `Xor` means "an odd number of parts match".
- `copy()` and `repr` work on the flat form; `repr` still shows grouping, e.g. `(((_ < 0) | (_ > 10)) & (_ != 20))`.
- Chains that alternate between junction types, e.g. `((a & b) | c) & d …`, still nest, but evaluation and `repr` walk the tree with an explicit stack, so 5,000 levels work. `~~x` is `x`.
- `_left` / `_right` give a binary view of the flat parts, so FIRE (#5/#7), which reads them, keeps working.

### 3. Fast wildcard matching (done)
See [Agex matching](#how-the-pieces-fit-together). Two tests guard it:
- a timing test: 5,000 items must finish in under a second;
- 200 random patterns compared against a brute-force search that uses the same tie rule.

### 4. Missing values, strictness, strings (mostly done)
- **Done:** an internal missing marker; filters skip missing fields (so `path['s'] != 50` no longer keeps rows without `s`); `missing=`; strings as leaves; plain key paths walked in a loop, so 5,000-level paths work.
- **Open: strict keys.** `docs/history.py` suggests a missing *required* key should raise, with `{'key'}` marking optional ones. An earlier version of this work implemented exactly that: plain keys raise `KeyError`/`IndexError`, `{'key'}` gives `None`, and parallel picks stay lenient. It's on `fix-package-import` in the contributor's fork and can be ported if you want it. Turning it on means updating `examples/nest.py` to use `{...}` where data may be absent.

### 5. tree_unpack (done)
- An explicit stack replaces recursion, so 5,000-level data works.
- Empty containers are kept as leaves.
- `[*tree]` explains to use `[*+tree]` or `[*-tree]`.
- Importing the module no longer prints.

### 6. Add CI (separate PR)
#10 adds this workflow, with current action versions and a Windows job. It is separate because it touches nothing else.

GitHub Actions running pytest on every supported Python would catch version-specific bugs. This review couldn't do that: the forward-reference bug fixed in #4 only shows up on 3.11–3.13. A minimal `.github/workflows/tests.yml`:

```yaml
name: tests
on: [push, pull_request]
jobs:
  pytest:
    runs-on: ubuntu-latest
    strategy:
      matrix:
        python-version: ["3.11", "3.12", "3.13", "3.14"]
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: ${{ matrix.python-version }}
      - run: pip install pytest
      - run: python -m pytest
```

### 7. Packaging (done)
Done as described below: a setuptools backend, numpy and pandas as the optional `pandas` extra, a `dev` extra, and `dist/` and `src/volve.egg-info/` deleted and ignored. `MANIFEST.in` adds `test/` (with its data) and `examples/` to the source archive, so the tests run from it.
- **Add a build backend** so `pip install .` and `python -m build` behave predictably:
  ```toml
  [build-system]
  requires = ["setuptools>=68"]
  build-backend = "setuptools.build_meta"
  ```
- **Make numpy and pandas optional.** The package code never imports them, so they could move to `[project.optional-dependencies]` until WATER needs them.
- **Stop committing build output.** `dist/volve-0.0.1-*` and `src/volve.egg-info/` are stale: the committed wheel contains `volve/example.py` and `volve/nest.py` and no `air` package. Delete them and add `dist/` and `*.egg-info/` to `.gitignore`.

### 8. Scratch files and `eval` (mostly done)
`src/volve/air/regex.py` and `src/volve/air/_keyword_bool.py` were `#%%` notebooks, not modules. Both raised `SyntaxError` on import and shipped inside the package. They are now `notebooks/regex.py` and `notebooks/keyword_bool.py`, so they no longer ship. Before either becomes real code:
- **Remove `eval`.** `regex.py` evaluates the text between slashes, and `_keyword_bool.py` evaluates `f'{subject} {op} {value}'`, which executes the data being tested. If a pattern or value ever comes from user input, that is arbitrary code execution. Look variables up in an explicit mapping instead, and use the `operator` module for comparisons.
- **Delete the stray import.** `regex.py` imports `example_package_chasemolenaar`. If someone registered that name on PyPI and a user installed it, running the cell would execute their code.

### 9. One meaning for `_` (open)
Two different objects are both conventionally called `_`. `volve.Nom()` builds logical patterns, and `volve.earth.nest._` (an `Indexer`) builds tree paths. The specs describe a single placeholder that does both: comparisons (`_ > 5`) and indexing (`_['age'] > 5`). Merging them would let `Logex` patterns work as `MultiDimensional` filters and vice versa.

## Merging with the other open PRs

| PR | With this PR |
|---|---|
| #6 tree-laws | Merged into this branch, so the two merge cleanly in either order. Its tuple-splicing rule is ported to the new `nest.py`, and all its law tests pass. |
| #9 | No overlap. |
| #5 / #7 FIRE | Text conflicts in `__init__.py` (both add exports), `air/nom.py` and, for #7, `.gitignore`. Resolution: union the exports, take this PR's `nom.py` and `.gitignore`, and update one `repr` assertion in `test_nom.py`. The branch `dev-fixes-with-fire` on the contributor's fork has that merge done: **806 passed, 3 skipped**, including every FIRE test. |

FIRE also depends on AIR internals, which this PR keeps working on purpose. It reads `And._left` / `_right`, which are now a binary view of the flat `_parts`, and `NomPod.op` / `.operand`, which `Nom` now builds for all six comparisons. Without that, merging the two broke 15 FIRE tests, and the duplicate `testpaths` key made `pyproject.toml` invalid.

`main` can't be imported on any Python version today. On 3.11–3.13 the `Logex` forward reference raises `NameError`, and on 3.14 `earth/nest.py` runs `from trees import *`. `dev` already fixes both (#4), and `dev` (with this PR) merges into `main` without conflicts.

## Open questions

1. **Strict missing keys?** See [#4](#4-missing-values-strictness-strings-mostly-done).
2. **Should `o == [list]` be per element,** as `docs/oh_matching.py` shows, given that it conflicts with `o` as the single-item wildcard?
3. **Should `AgexResult` stay a subclass of `Agex`?** Today a result can itself be used as a pattern, which is harmless but odd.
4. **Leftmost or greedy `...`?** When two placements of the fixed pieces match equally well, this PR picks the leftmost, so `Agex([..., 1, 2, ...]) == [1, 9, 9, 2]` gives `[True, False, True, True]`. A note in `docs/oh_matching.py` says "Ohs should be greedy", which would pick the rightmost: `[True, True, False, True]`. Changing it is one comparison in `_match_wild` plus the tie rule in the brute-force test.
5. **`&`, `|` and `~` on tree filters?** The `nest.py` docstring described `(_['sex'] == 'M') & (_['age'] > 30)`, which doesn't exist yet. Today filters apply one after another: `J[:, _['sex'] == 'M', _['age'] > 30]`. This fits with giving `_` one meaning ([#9](#9-one-meaning-for-_-open)).

## Security summary

There is no network access, no file writes and no deserialization, so the attack surface is small.

- **Slow input (fixed in this PR).** The cubic wildcard search let a long list tie up the CPU for seconds, so untrusted input could stall a program.
- **Out of the package:** the `eval` and stray-import issues in [#8](#8-scratch-files-and-eval-mostly-done) are now only in `notebooks/`, which doesn't ship.
- **Safe:** `test/data/trees.py` reads `space_services.json` with `json.load`.

## Tests

Run `python -m pytest` from the repository root. `pyproject.toml` sets `pythonpath = src`, so no install is needed. Result: **476 passed** on Python 3.11, 3.12, 3.13 and 3.14 with numpy and pandas installed, and 465 passed (the numpy/pandas file skipped) without them. The same suite passes against the installed wheel and from the unpacked source archive. `mypy src/volve` is clean.

Beyond the suite, this review fuzzed each part against a small, obviously-correct reference implementation: 4,000 random `Agex` patterns (nested lists, `o`, `...`, Logex, `None`), 3,000 random Logex trees (results, `repr`, copies, FIRE's binary view, short-circuit order), and 3,000 random JSON trees (paths, the laws from #6, rebuilding, slices and filters). They all agree.

| File | Covers |
|---|---|
| `test_agexes.py` | your original six cases, parametrized so a failure names the case |
| `test_agex_semantics.py` | `o` behaviour; item-by-item vs. wildcard matching; mixing `o` and `...`; truthiness and `in` (including a tic-tac-toe row); shape mismatches; nested patterns; copying; the 5,000-item timing test; 200 random patterns vs. brute force; a property test that splicing `...` into a list always fully matches it |
| `test_logex.py` | every comparison; `&`/`|`/`^`/`~`; chained comparisons raising; flattening and `repr`; rejecting non-`Logex` operands; 5,000-condition chains; XOR parity; errors in custom `Pod`s staying visible |
| `test_nest.py` | filters with every comparison and `.contains`; missing fields in filters; stored `None` vs. missing and `missing=`; strings as leaves; 5,000-level paths; queries against the real `events`, `grades`, `test` and cube fixtures in `test/data/trees.py` |
| `test_tree_unpack.py` | paths and leaves; empty containers; rebuilding data from paths and leaves; the `MultiDimensional(d)[[*+t]] == [*-t]` invariant on 50 random trees; 5,000-level data; no output on import |
| `test_fixes.py` | your #4 regression tests, plus running `examples/nest.py` |
| `test_laws.py` | from #6: `data[[*+data]] === [*-data]`, the empty path, successive indexing, and tuple splicing, on nine trees |
| `test_examples.py` | every file in `examples/` runs |
| `test_edge_inputs.py` | other mappings and sequences (`MappingProxyType`, `UserDict`, `deque`, `range`), sets, what `Agex(...)` accepts, cycles and shared subtrees, copying and pickling patterns, `o` as a singleton, comparing two patterns, 5,000-deep nested tuples in a path |
| `test_numpy_pandas.py` | arrays and Series against `Agex` from either side, Series with a non-default index, nested arrays, numpy scalars, `NaN` / `NA` / `NaT` with `Nom`, slicing and filtering arrays and Series, comparing a whole array, and DataFrames left alone. Skipped when numpy or pandas isn't installed |

**Not covered:**
- CI: the versions above were run by hand until #10 ([#6](#6-add-ci-separate-pr)) lands.
- The scratch files.

## Projects this fits

- **JSON and API exploration:** `[*+tree]` maps an unfamiliar response, and `MultiDimensional` filters pull out what you need, e.g. the names of endpoints with a given auth value in a Postman collection.
- **Diffing two JSON documents** by comparing their `[*+tree]` paths.
- **Patterns in event logs and time series:** `Agex([login, ..., purchase])`, or `[..., _ < 0, _ > 0, ...]` for sign flips. Long inputs are practical now that matching is linear.
- **Board games:** tic-tac-toe or Connect-Four wins with `Agex` rows (`Agex(['x', 'x', 'x']) in board`).
- **Validation rules:** reusable `Logex` conditions applied to records. They could become pandas filters once WATER exists.
