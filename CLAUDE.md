# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

`volve` is an early-stage (v0.0.1) Python query library (requires Python >=3.11; no runtime dependencies, numpy and pandas are optional) that aims to unify query styles from SQL/Pandas, Datalog/Prolog, Cypher, JMESPath, Egison and APL through operator overloading. Most of the design lives in `docs/` and is ahead of the implementation. Expect placeholder code and exploratory work in progress. New work lands on `dev`, which is merged into `main` in batches.

## Build / test

- Packaging: `pyproject.toml` (src layout, setuptools backend). Build with `python -m build`; `dist/` and `*.egg-info/` are ignored. No runtime dependencies: numpy/pandas are the optional `pandas` extra. `pip install -e .[dev]` adds pytest, ruff, mypy and build.
- Tests: pytest, configured in `pyproject.toml` (`testpaths = test`, `pythonpath = src`, so no install is needed). Run all with `python -m pytest`; one test with `python -m pytest test/test_agexes.py::test_all`. `test/test_examples.py` runs every file in `examples/`, so examples must keep running (`examples/nest.py` without `space_services.json`). `ruff check .` and `mypy` are clean, configured in `pyproject.toml` (mypy isn't strict yet). CI runs `tests.yml` and `lint.yml` on pull requests and on pushes to `main` and `dev`.
- Notebook-style scratch files with `#%%` cells are meant to be run interactively (VS Code / Jupyter). They are not importable modules: `docs/*.py` and `notebooks/*.py` (`regex.py`, `keyword_bool.py`, which still use `eval`). Keep scratch code out of `src/`, which is what ships.
- Python 3.14 defers annotation evaluation, so it won't catch forward-reference errors that 3.11–3.13 raise. Use `from __future__ import annotations` in modules with self-referencing type hints.

## Pull requests

The maintainers review slowly and are still settling the architecture, so keep pull requests small:
- One PR does one thing in one domain: a code fix, a feature, docs, tests, or tooling (build, lint, CI, `.gitignore`). If a change touches more than one domain, split it into separate PRs. Never bundle many unrelated fixes into one PR.
- A PR should be reviewable in one sitting. Several small PRs beat one large one, even if they arrive together.
- Don't slip unrelated cleanups into a PR; open another one.
- If a PR needs another unmerged PR, branch from that PR's branch (PRs to this repo target `dev`, so the earlier commits show in the diff) and start the description with "Depends on #N; only the last commit(s) are new", naming the commits.
- Big design questions (what `_` means, strict vs lenient missing keys, and so on) go in an issue, not a PR.

## Code standards

Follow `CONTRIBUTING.md` (#9). In practice:
- Every module, class and top-level function has a docstring, private helpers and test helpers included. Test functions can rely on descriptive names instead. A function longer than 10 lines needs a docstring or comments.
- Comments say what is happening and why; clear code shows how.
- Every parameter and return value in `src/` has a type hint. mypy isn't strict yet, so it won't flag a missing one: check by hand. Anything user-facing must be fully explicit.
- Aim for 80 columns or fewer, and never go over 120 (ruff enforces 120).
- AI-written code: the person who opens the PR must audit, test and understand every line. Small PRs keep that review possible.

## Before anything leaves this machine

Never push automatically. A push, a new PR, an edit to a PR description, an issue or a comment all wait for these three steps, every time. Local commits don't need to wait.

1. **Test it thoroughly.**
   - Run `python -m pytest -W error`, `ruff check .` and `mypy`. Run the tests on Python 3.11 and on the newest Python, each with and without numpy and pandas.
   - For new or changed behavior, try the edge cases: empty input, `None`, strings, nested and very deep data, numpy arrays and pandas Series, very large inputs, data that contains itself, pickling and copying, and subclasses.
   - Where there's a simple reference version, compare against it on random inputs.
   - Plant a bug in the new code to confirm a test fails.
   - Check security: no `eval`/`exec`, no unbounded time or memory on large or untrusted input, and run `bandit -r src`.
   - Re-check every claim the PR description makes (test counts, timings, "fails without the fix") against what you actually ran.
2. **Walk the user through it** in plain language: what each changed line does and why, what was tested, and what couldn't be tested.
3. **Wait for the user's yes** for that specific push. A yes for one push doesn't cover the next.

## Architecture: the "elements"

`docs/specs.py` sets out the organizing idea: four "elemental" query approaches, each meant to become a subpackage, all interoperating:
- **AIR**: logical/pattern matching (Prolog/Datalog/Egison) → `src/volve/air/`
- **EARTH**: tree/path indexing (JMESPath) → `src/volve/earth/`
- **FIRE**: graph (Cypher). Open PRs #5 / #7 add `src/volve/fire/`.
- **WATER**: relational (SQL/Pandas/Polars). Not started.

Other stated goals: every volve object behaves like an array (vectorized/parallel results), control flow expressed as data (dicts/JSON), and concision.

### AIR: "Gexes" (pattern-matching objects)
Key convention: **`==` means "pattern matches", not object equality** (use `is` for identity). Patterns are built by overloading comparison and bitwise operators on placeholder objects:
- `logex.py`: `Logex` ABC, a predicate tree. `__eq__`/`__ne__` against a non-Logex value evaluates the predicate. `&`, `|`, `^`, `~` build `And`/`Or`/`Xor`/`Not` nodes; junctions only accept `Logex` operands (else `NotImplemented`) and same-type chains are flattened into one n-ary node (`_parts`). `_left` / `_right` give a binary view of it, which FIRE (#5/#7) reads, so keep them. `__call__` and `repr` walk the tree with an explicit stack (`_evaluate`, `_render`), so deep mixed trees don't recurse; `~~x` is `x`. Subclasses implement `__call__(value) -> bool` and `copy()`. `Logex.__bool__` deliberately raises `TypeError`: `and`/`or`/`not` and chained comparisons (`18 < _ < 65`) would otherwise silently drop a condition. Don't remove it.
- `pod.py`: `Pod(clo, desc)` is the leaf Logex wrapping a closure. Errors from the closure propagate.
- `nom.py`: `Nom` is the anonymous placeholder, used as `_ = Nom()`. All six comparisons return a `NomPod` (a `Pod` with `op` and `operand`, which FIRE reads), which treats an incomparable value (`'a' < 5`) as no match.
- `oh.py` / `agex.py`: `o` matches any single non-`None` value; `...` (Ellipsis) inside an `Agex` matches a run of zero or more non-`None` values. Patterns nest inside lists/tuples, and `Agex` copies its input. `Agex(pattern) == items` always returns an `AgexResult` (subclass of `Agex`): call it for a plain list; `bool()` is true only if the shape fits (`result.fits`) and every item matched; `!=` gives the item-wise negation, which as a bool means "not a full match" (`negated=True`). Non-sequences (numbers, dicts, iterators) and strings never fit: strings are single values, as in EARTH. numpy arrays and pandas Series are sequences: `Agex` sets `__array_ufunc__ = None` and `__pandas_priority__` so `array == agex` reaches `Agex.__eq__`, and reads items by position. volve never imports numpy/pandas; `test_numpy_pandas.py` skips without them. `_match_wild` is a DP that picks the placement with the most matches (leftmost on ties) in O(items x pattern) using a right-to-left running maximum; `test_agex_semantics.py` checks it against a brute-force search, so keep the tie rule in sync with that test. `docs/oh_matching.py` has the intended semantics.

### EARTH
- `nest.py`: `Indexer` / `IndexPath`. `_['a', 0, :, 'b']` builds a path tuple, and comparisons (or `.contains(x)`, since `in` can't be overloaded) attach a condition, stored as `op` + `operand`. The operand can be another plain `IndexPath`, looked up in the same element (`_['a'] < _['b']`). `_['a']['b']` extends a path. Like `Logex`, `IndexPath.__bool__` raises. `MultiDimensional` resolves index tuples (the module docstring has examples):
  - Plain keys are walked in a loop (deep paths are fine). A missing key or index is the internal `_MISSING` marker, which becomes `missing` (default `None`) in output; filters never match it. Strings/bytes are leaves.
  - A slice fans out (over values on a dict).
  - A list gives parallel picks, where a tuple inside it is a deep path. A filter inside picks raises (picks keep positions).
  - A tuple anywhere in the path is spliced in, unless it is a stored dict key (from #6): `J[('a', 'b'), 'c'] == J['a', 'b', 'c']`.
  - A conditioned `IndexPath` filters list elements, or keeps or drops a single value. Dropped values use the internal `_SKIP` sentinel.
- `tree_unpack.py`: `[*+tree]` (all paths) and `[*-tree]` (all leaves), in matching order, so `MultiDimensional(d)[[*+tree]] == [*-tree]`. Tuples are walked like lists, any `Mapping` like a dict, empty containers are leaves, and walks use an explicit stack that raises `ValueError` on a cycle. `test/test_laws.py` (from #6) checks the identities.

### Shared
`src/volve/_sequence.py`: `is_sequence` / `is_mapping`, the one rule for what both AIR and EARTH walk as a sequence (lists, tuples, ranges, deques, arrays, Series; not strings, any `Mapping`, sets, 0-d arrays or DataFrames). Use it rather than `isinstance(x, list)` or `dict`.

### Public API
`src/volve/__init__.py` exports `Agex`, `AgexResult`, `Indexer`, `IndexPath`, `Logex`, `MultiDimensional`, `Nom`, `o`, `Oh`, `Pod`, `Tree`. Keep the imports and `__all__` in sync when adding exports. `src/volve/volve.py` holds an empty placeholder `volve` class.

## Docs
`docs/specs.py` (spec and glossary: Plock, Nom, Gex, Logex, Agex, etc.), `docs/air_doc.py` (Gex semantics), `docs/oh_matching.py`, `docs/history.py`, and `docs/ideas.py` (a large ideation dump) are prose and pseudo-code saved as `.py` files. They are not executable. Read the glossary in `specs.py` before naming new concepts.
