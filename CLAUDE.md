# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

`volve` is an early-stage (v0.0.1) Python query library (requires Python >=3.11; deps: numpy, pandas) that aims to unify query styles from SQL/Pandas, Datalog/Prolog, Cypher, JMESPath, Egison and APL through operator overloading. Most of the design lives in `docs/` and is ahead of the implementation. Expect placeholder code and exploratory work in progress. New work lands on `dev`, which is merged into `main` in batches.

## Build / test

- Packaging: `pyproject.toml` (src layout, no build backend declared). Build with `python -m build`. The built artifacts in `dist/` and `src/volve.egg-info/` are committed and stale.
- Tests: pytest, configured in `pyproject.toml` (`testpaths = test`, `pythonpath = src`, so no install is needed). Run all with `python -m pytest`; one test with `python -m pytest test/test_agexes.py::test_all`. `test/test_fixes.py` also runs `examples/nest.py`, so that example must keep running without `space_services.json`. No linter or CI config.
- Notebook-style scratch files with `#%%` cells are meant to be run interactively (VS Code / Jupyter). They are not importable modules: `docs/*.py`, `src/volve/air/regex.py`, `src/volve/air/_keyword_bool.py`. Keep scratch code out of modules that `__init__.py` imports, or `import volve` breaks.
- Python 3.14 defers annotation evaluation, so it won't catch forward-reference errors that 3.11–3.13 raise. Use `from __future__ import annotations` in modules with self-referencing type hints.

## Architecture: the "elements"

`docs/specs.py` sets out the organizing idea: four "elemental" query approaches, each meant to become a subpackage, all interoperating:
- **AIR**: logical/pattern matching (Prolog/Datalog/Egison) → `src/volve/air/`
- **EARTH**: tree/path indexing (JMESPath) → `src/volve/earth/`
- **FIRE**: graph (Cypher). Not started.
- **WATER**: relational (SQL/Pandas/Polars). Not started.

Other stated goals: every volve object behaves like an array (vectorized/parallel results), control flow expressed as data (dicts/JSON), and concision.

### AIR: "Gexes" (pattern-matching objects)
Key convention: **`==` means "pattern matches", not object equality** (use `is` for identity). Patterns are built by overloading comparison and bitwise operators on placeholder objects:
- `logex.py`: `Logex` ABC, a predicate tree. `__eq__`/`__ne__` against a non-Logex value evaluates the predicate. `&`, `|`, `^`, `~` build `And`/`Or`/`Xor`/`Not` nodes; junctions only accept `Logex` operands (else `NotImplemented`) and same-type chains are flattened into one n-ary node, so evaluation is a loop, not recursion. Subclasses implement `__call__(value) -> bool` and `copy()`. `Logex.__bool__` deliberately raises `TypeError`: `and`/`or`/`not` and chained comparisons (`18 < _ < 65`) would otherwise silently drop a condition. Don't remove it.
- `pod.py`: `Pod(clo, desc)` is the leaf Logex wrapping a closure. Errors from the closure propagate.
- `nom.py`: `Nom` is the anonymous placeholder, used as `_ = Nom()`. All six comparisons return a `Pod` built by `_comparison`, which treats an incomparable value (`'a' < 5`) as no match.
- `oh.py` / `agex.py`: `o` matches any single non-`None` value; `...` (Ellipsis) inside an `Agex` matches a run of zero or more non-`None` values. Patterns nest inside lists/tuples, and `Agex` copies its input. `Agex(pattern) == items` always returns an `AgexResult` (subclass of `Agex`): call it for a plain list; `bool()` is true only if the shape fits (`result.fits`) and every item matched. `_match_wild` is a DP that picks the placement with the most matches (leftmost on ties) in O(items x pattern) using a right-to-left running maximum; `test_agex_semantics.py` checks it against a brute-force search, so keep the tie rule in sync with that test. `docs/oh_matching.py` has the intended semantics.

### EARTH
- `nest.py`: `Indexer` / `IndexPath`. `_['a', 0, :, 'b']` builds a path tuple, and comparisons (or `.contains(x)`, since `in` can't be overloaded) attach a condition. Like `Logex`, `IndexPath.__bool__` raises. `MultiDimensional` resolves index tuples (the module docstring has examples):
  - Plain keys are walked in a loop (deep paths are fine). A missing key or index is the internal `_MISSING` marker, which becomes `missing` (default `None`) in output; filters never match it. Strings/bytes are leaves.
  - A slice fans out (over values on a dict).
  - A list gives parallel picks, where a tuple inside it is a deep path.
  - A conditioned `IndexPath` filters list elements, or keeps or drops a single value. Dropped values use the internal `_SKIP` sentinel.
- `tree_unpack.py`: `[*+tree]` (all paths) and `[*-tree]` (all leaves), in matching order, so `MultiDimensional(d)[[*+tree]] == [*-tree]`. Empty containers are leaves; walks use an explicit stack.

### Public API
`src/volve/__init__.py` exports `Agex`, `AgexResult`, `Indexer`, `IndexPath`, `Logex`, `MultiDimensional`, `Nom`, `o`, `Oh`, `Pod`. Keep the imports and `__all__` in sync when adding exports. `src/volve/volve.py` holds an empty placeholder `volve` class.

## Docs
`docs/specs.py` (spec and glossary: Plock, Nom, Gex, Logex, Agex, etc.), `docs/air_doc.py` (Gex semantics), `docs/oh_matching.py`, `docs/history.py`, `docs/REVIEW.md` (code review: design decisions, open improvements and questions), and `docs/ideas.py` (a large ideation dump) are prose and pseudo-code saved as `.py` files. They are not executable. Read the glossary in `specs.py` before naming new concepts.
