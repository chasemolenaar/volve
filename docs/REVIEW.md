# Review of volve `dev`

This page explains how the `dev` branch was evaluated and why the accompanying pull request changes what it changes. It also collects the recommended improvements, with their status. The bug fixes themselves are listed in the pull request description, not here.

- **Reviewed:** `dev` at `3b4f943` ("Added Path (*+) and Leaf (*-) unpacking operators"), including #4.
- **How:**
  - Read all source, docs, examples and tests.
  - Reproduced each suspected problem with a small script before changing anything.
  - Re-ran the script after the fixes.
  - Wrote the pytest suite described below.
- **Python:** 3.14 only. Nothing was run on 3.11–3.13 (see [CI](#6-add-ci-open)).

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

**tree_unpack.** `[*+tree]` lists every path from the root to a leaf, and `[*-tree]` lists the leaves in the same order. So `MultiDimensional(data)[[*+tree]] == [*-tree]`. Empty dicts and lists count as leaves, so the two lists are enough to rebuild the data.

## Design decisions in the pull request

These are judgment calls. Each is easy to revisit.

| Decision | Why |
|---|---|
| `Agex == …` always returns an `AgexResult`, a subclass of `Agex` | Keeps your design ("comparison returns Agex", call it for a list) while making `if pattern == items:` and `items in [pattern]` work. A shape mismatch gives all-`False` with `result.fits == False` instead of a bare `False`, so the type is always the same. |
| `bool(AgexResult)` = fits and every item matched | Matches how people read `if pattern == data:`. |
| `pattern != items` negates item by item | Mirrors `==` (numpy-style). As a bool it means "every item mismatched", not "not a full match". For that, use `not (pattern == items)`. |
| `&` / `|` / `^` return `NotImplemented` for non-`Logex` operands | `(_ > 1) & 5` fails when it's written, not later when it's tested. Returning `NotImplemented` (not raising) leaves room for future types to define `__rand__`. |
| Only `Nom`'s built-in comparisons treat incomparable values as "no match" | `'a' == (_ < 5)` is `False`, but an error inside a hand-written `Pod` closure still surfaces. |
| Missing keys stay lenient (`None`) | `examples/nest.py` relies on it, and your tests run that file. `MultiDimensional(data, missing=sentinel)` lets you tell missing apart from a stored `None`. See [open questions](#open-questions). |
| Strings are leaves | Indexing into `'Alpha'` returning `'A'` was never intended in the docs, and it made `:` fan out over characters. |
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
| 6 | Add CI | Open |
| 7 | Fix packaging | Open |
| 8 | Move scratch files out of the package; remove `eval` | Open |
| 9 | Give `_` one meaning | Open |

### 1. Agex result truthiness (done)
Before, an `Agex` result counted as true even when nothing matched, so `if Agex([1, 2]) == [1, 3]:` passed and `[1, 3] in [Agex([1, 2])]` was `True`. `AgexResult.__bool__` now checks for a full match. See the first two decisions above.

### 2. Logex operands and recursion (done)
- Non-`Logex` operands are rejected when the pattern is built.
- `And`, `Or` and `Xor` hold a flat tuple of parts, and `Xor` means "an odd number of parts match".
- `copy()` and `repr` work on the flat form; `repr` still shows grouping, e.g. `(((_ < 0) | (_ > 10)) & (_ != 20))`.
- Only chains that alternate between different junction types, e.g. `((a & b) | c) & d …`, still nest. That's rare in practice.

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

### 6. Add CI (open)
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

### 7. Packaging (open)
- **Add a build backend** so `pip install .` and `python -m build` behave predictably:
  ```toml
  [build-system]
  requires = ["setuptools>=68"]
  build-backend = "setuptools.build_meta"
  ```
- **Make numpy and pandas optional.** The package code never imports them, so they could move to `[project.optional-dependencies]` until WATER needs them.
- **Stop committing build output.** `dist/volve-0.0.1-*` and `src/volve.egg-info/` are stale: the committed wheel contains `volve/example.py` and `volve/nest.py` and no `air` package. Delete them and add `dist/` and `*.egg-info/` to `.gitignore`.

### 8. Scratch files and `eval` (open)
`src/volve/air/regex.py` and `src/volve/air/_keyword_bool.py` are `#%%` notebooks, not modules. Both raise `SyntaxError` on import, and both ship inside the package. Move them to e.g. `notebooks/` before either becomes real code, then:
- **Remove `eval`.** `regex.py` evaluates the text between slashes, and `_keyword_bool.py` evaluates `f'{subject} {op} {value}'`, which executes the data being tested. If a pattern or value ever comes from user input, that is arbitrary code execution. Look variables up in an explicit mapping instead, and use the `operator` module for comparisons.
- **Delete the stray import.** `regex.py` imports `example_package_chasemolenaar`. If someone registered that name on PyPI and a user installed it, running the cell would execute their code.

### 9. One meaning for `_` (open)
Two different objects are both conventionally called `_`. `volve.Nom()` builds logical patterns, and `volve.earth.nest._` (an `Indexer`) builds tree paths. The specs describe a single placeholder that does both: comparisons (`_ > 5`) and indexing (`_['age'] > 5`). Merging them would let `Logex` patterns work as `MultiDimensional` filters and vice versa.

## Open questions

1. **Strict missing keys?** See [#4](#4-missing-values-strictness-strings-mostly-done).
2. **Should `o == [list]` be per element,** as `docs/oh_matching.py` shows, given that it conflicts with `o` as the single-item wildcard?
3. **Should `pattern != items` as a bool mean "not a full match"** instead of "every item mismatched"?
4. **Should `AgexResult` stay a subclass of `Agex`?** Today a result can itself be used as a pattern, which is harmless but odd.

## Security summary

There is no network access, no file writes and no deserialization, so the attack surface is small.

- **Slow input (fixed in this PR).** The cubic wildcard search let a long list tie up the CPU for seconds, so untrusted input could stall a program.
- **Still open:** the `eval` and stray-import issues in [#8](#8-scratch-files-and-eval-open).
- **Safe:** `test/data/trees.py` reads `space_services.json` with `json.load`.

## Tests

Run `python -m pytest` from the repository root. `pyproject.toml` sets `pythonpath = src`, so no install is needed. Result: **373 passed** on Python 3.14.

| File | Covers |
|---|---|
| `test_agexes.py` | your original six cases, parametrized so a failure names the case |
| `test_agex_semantics.py` | `o` behaviour; item-by-item vs. wildcard matching; mixing `o` and `...`; truthiness and `in` (including a tic-tac-toe row); shape mismatches; nested patterns; copying; the 5,000-item timing test; 200 random patterns vs. brute force; a property test that splicing `...` into a list always fully matches it |
| `test_logex.py` | every comparison; `&`/`|`/`^`/`~`; chained comparisons raising; flattening and `repr`; rejecting non-`Logex` operands; 5,000-condition chains; XOR parity; errors in custom `Pod`s staying visible |
| `test_nest.py` | filters with every comparison and `.contains`; missing fields in filters; stored `None` vs. missing and `missing=`; strings as leaves; 5,000-level paths; queries against the real `events`, `grades`, `test` and cube fixtures in `test/data/trees.py` |
| `test_tree_unpack.py` | paths and leaves; empty containers; rebuilding data from paths and leaves; the `MultiDimensional(d)[[*+t]] == [*-t]` invariant on 50 random trees; 5,000-level data; no output on import |
| `test_fixes.py` | your #4 regression tests, plus running `examples/nest.py` |

**Not covered:**
- Python 3.11–3.13 (needs CI, [#6](#6-add-ci-open)).
- numpy and pandas inputs (not installed while reviewing).
- The scratch files.

## Projects this fits

- **JSON and API exploration:** `[*+tree]` maps an unfamiliar response, and `MultiDimensional` filters pull out what you need, e.g. the names of endpoints with a given auth value in a Postman collection.
- **Diffing two JSON documents** by comparing their `[*+tree]` paths.
- **Patterns in event logs and time series:** `Agex([login, ..., purchase])`, or `[..., _ < 0, _ > 0, ...]` for sign flips. Long inputs are practical now that matching is linear.
- **Board games:** tic-tac-toe or Connect-Four wins with `Agex` rows (`Agex(['x', 'x', 'x']) in board`).
- **Validation rules:** reusable `Logex` conditions applied to records. They could become pandas filters once WATER exists.
