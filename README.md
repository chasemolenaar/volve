# volve

A query library for Python that borrows ideas from SQL, Pandas, Datalog, Cypher, JMESPath, Egison and APL, and writes them with ordinary Python operators.

> **Status: early and experimental (v0.0.1).** The design in `docs/` is ahead of the code, and names and behavior may still change. The examples below describe the `dev` branch.

```python
from volve import Agex, MultiDimensional, Nom, o
from volve.earth.nest import _ as path

_ = Nom()

adult = (_ >= 18) & (_ < 65)
30 == adult                                # True: a pattern, built from operators

Agex([1, o, ..., 9]) == [1, 2, 3, 4, 9]    # truthy: a regex-like pattern over a list

people = [{"name": "Ada", "age": 36}, {"name": "Linus", "age": 12}]
MultiDimensional(people)[path["age"] >= 18, "name"]   # ['Ada']: a query into nested data
```

## Install

volve needs Python 3.11 or newer and has no required dependencies.

```bash
pip install -e .            # from a clone of this repository
pip install -e .[pandas]    # also numpy and pandas, which volve can read but doesn't need
pip install -e .[dev]       # also pytest, ruff, mypy and build, for working on volve
```

The `volve` 0.0.1 release on PyPI is older than this repository, so install from a clone for now.

## The one rule to remember: `==` means "matches"

On a volve pattern, `==` asks "does this value match the pattern?" and not "are these the same object?". `pattern == value` and `value == pattern` both work. To ask whether two patterns are the same object, use `is`.

A pattern can't be used as a plain `True`/`False`, because Python's `and`, `or`, `not` and chained comparisons like `18 < _ < 65` can't be overloaded and would silently drop a condition. volve raises a `TypeError` instead, and you write `&`, `|`, `^` and `~`:

```python
(_ > 18) & (_ < 65)     # right
# 18 < _ < 65           # TypeError: use (_ > 18) & (_ < 65)
```

## The "elements"

volve is organized around four kinds of query, named after the classical elements:

| Element | Kind of query | Like | Where | State |
|---|---|---|---|---|
| **AIR** | logic and pattern matching | Prolog, Datalog, Egison, regex | `volve.air` | working |
| **EARTH** | paths into nested data (trees, JSON) | JMESPath, Pandas indexing | `volve.earth` | working |
| **FIRE** | graphs | Cypher | `volve.fire` | proposed (#5, #7) |
| **WATER** | tables | SQL, Pandas, Polars | | not started |

The goal is that they work together: a pattern from AIR can filter a path in EARTH, and so on.

## AIR: patterns

### `Nom` (`_`): a placeholder for "the value"

`_ = Nom()` stands for whatever value is being tested. Comparing it builds a predicate called a **Logex** (logical expression):

```python
from volve import Nom

_ = Nom()
is_teen = (_ >= 13) & (_ <= 19)

15 == is_teen        # True
40 == is_teen        # False
is_teen(15)          # True: a Logex is also a function
~is_teen             # "not a teen"
(_ < 0) | (_ > 100)  # either one
(_ > 0) ^ (_ > 10)   # exactly one of them (xor)
'a' == (_ < 5)       # False: values that can't be compared don't match
```

`repr(is_teen)` prints `((_ >= 13) & (_ <= 19))`, so patterns are easy to inspect.

### `Pod`: a predicate from any function

When a comparison isn't enough, wrap a function. The second argument is the text that `repr` shows:

```python
from volve import Pod

even = Pod(lambda x: x % 2 == 0, "even")
4 == even & (_ > 0)  # True
```

### `o` and `...`: patterns over lists (`Agex`)

An **Agex** (array expression) is a pattern for a whole list, a little like a regular expression:

- `o` matches any one item that isn't `None`.
- `...` (Python's `Ellipsis`) matches a run of zero or more items that aren't `None`.
- Any other item must match the item at that position, so a value, a Logex or a nested pattern all work.

```python
from volve import Agex, o

Agex([1, o, 3]) == [1, 2, 3]                # every item matches
Agex([1, ..., 9]) == [1, 2, 3, 9]           # ... covers 2, 3
Agex([[1, ...], o]) == [[1, 2], 5]          # patterns nest
Agex([_ > 0, ...]) == [5, 6, 7]             # Logexes work as items
```

The result of `==` is an `AgexResult` with one `True` or `False` per item, so you can see where a match failed:

```python
result = Agex([1, o, 3]) == [1, 2, 4]
result()        # [True, True, False]
bool(result)    # False: as a bool, "did every item match?"
result.fits     # True: the list had the right shape, only an item differed
bool(Agex([1, o, 3]) != [1, 2, 4])   # True: "was it not a full match?"
```

Strings count as single values, not lists of characters. To match characters, pass `list("abc")`. numpy arrays and pandas Series are read like lists, by position.

## EARTH: queries into nested data

### `MultiDimensional`: index nested lists and dicts in one go

Wrap your data, then index it with a path. Each part of the path is one of a few kinds:

```python
from volve import MultiDimensional
from volve.earth.nest import _ as path   # a different `_`: it builds paths, not Logexes

shop = {"items": [
    {"name": "pen",   "price": 2,  "tags": ["office"]},
    {"name": "lamp",  "price": 30, "tags": ["home", "office"]},
    {"name": "chair", "price": 80},
]}
J = MultiDimensional(shop)

J["items", 0, "name"]                       # 'pen'                  keys and indexes, like d[..][..]
J["items", :, "name"]                       # ['pen', 'lamp', 'chair']  a slice fans out over a list
J["items", 0, ["name", "price"]]            # ['pen', 2]             a list picks several things
J["items", path["price"] > 10, "name"]      # ['lamp', 'chair']      a condition filters
J["items", path["tags"].contains("home"), "name"]   # ['lamp']        `in` can't be overloaded
J["items", 2, "tags"]                       # None                   a missing key gives None
```

A few more rules:

- **Missing keys and indexes** give `None`. Pass `MultiDimensional(data, missing=MISSING)` with your own sentinel object if you need to tell "missing" apart from a stored `None`. A filter never matches a missing value.
- **A condition can compare two fields of the same item:** `J["items", path["spent"] > path["budget"]]`.
- **Filters stack:** `J["items", path["price"] > 1, path["price"] < 50, "name"]` applies both. (`&` and `|` between path conditions aren't supported yet.)
- **A slice on a dict** fans out over its values.
- **Strings are leaves.** Indexing into a string gives the missing value.
- **A tuple inside the path is part of the path:** `J[("items", 0), "name"]` is `J["items", 0, "name"]`, unless that tuple is itself a key of the dict.

### `Tree`: every path and every leaf

`[*+Tree(data)]` lists every path to a leaf, and `[*-Tree(data)]` lists every leaf, in the same order:

```python
from volve import Tree

data = {"a": [1, 2], "b": {"c": 3}}
[*+Tree(data)]      # [('a', 0), ('a', 1), ('b', 'c')]
[*-Tree(data)]      # [1, 2, 3]

MultiDimensional(data)[[*+Tree(data)]] == [*-Tree(data)]   # True: the paths lead to the leaves
```

Empty lists and dicts count as leaves, so the paths and leaves are enough to rebuild the data.

## Learn more

- `examples/` has short runnable scripts. They're also run by the tests.
- `docs/specs.py` has the overall plan and a glossary of volve's terms (Plock, Nom, Gex, Logex, Agex and others).
- `docs/air_doc.py` and `docs/oh_matching.py` describe how pattern matching is meant to work.
- `docs/ideas.py` is a long list of ideas that aren't built yet.

The files in `docs/` are notes and sketches saved as `.py` files. They aren't meant to run.

## Contributing

```bash
pip install -e .[dev]
python -m pytest        # all tests; numpy/pandas tests skip if those aren't installed
```

Small pull requests that each do one thing are the easiest to review. Open an issue for design questions.

## License

MIT. See `LICENSE`.
