# Volve code style

For agents and people writing code in this repository. Follow [CONTRIBUTING.md](CONTRIBUTING.md)
(PEP 8, type hints on every callable, docstrings, 80 columns preferred and 120 at most) and the
rules below, gathered from code review. They apply to tests and examples as well as `src/`.
Readability and findability come first: a reader should find where a decision lives in the blink
of an eye, and changing a design should touch as little code as possible. No black boxes.

## Comments

- Above each function, write one comment that mimics its signature with example values, so the
  reader sees why it exists:

  ```py
  # _hop_spec(slice('R', None)) -> ('R', "out"), _hop_spec(slice(0, 5)) -> None
  def _hop_spec(item: slice) -> tuple[str | Rel, str] | None:
  ```

- Put a short comment above each block of code saying what it is for. Say what happens, not how.
- Wrap names of real variables in backticks: `` # `near` is bound and `far` is the next variable ``.
- Short comments may sit to the right of a line to keep a table of cases clear.
- A class docstring summarizes its methods briefly at the top; short methods then need no
  docstring of their own.

## Shape of the code

- Reduce lines of code (almost) as much as possible, without hiding anything.
- Write simple `def ...: return ...` functions on one line. Line up the bodies of neighbouring
  one-liners, with no blank lines between them:

  ```py
  def evaluate(self, env: Bindings) -> object: return env.get(self)
  def key(self) -> tuple[object, ...]:         return ("variable", id(self))
  def variables(self) -> set[Variable]:        return {self}
  ```

- When overloading many dunder methods, assign them from a factory (often over the `operator`
  module) instead of writing a `def` for each, under a comment naming the group:

  ```py
  # Compare when comparison operator (==, !=, <, <=, >, >=)
  __eq__ = _compares("==")
  __lt__ = _compares("<")
  ```

- Class-level assignments such as `__hash__`, `__iter__ = None` and constants go at the top of
  the class, before `__init__`, unless they belong next to a related method
  (`__or__ = __and__` stays by `__and__`).
- Keep assignments at the top of a function and returns at the end, at the same level of nesting.

## Conditionals

- Use `match`/`case` instead of chains of `isinstance` checks, and avoid nesting. When matching
  a tuple, wrap every case in parentheses, except the default `case _:`.

  ```py
  match (forward, hop.direction):
      case (True, "out") | (False, "in"): return outgoing()
      case (True, "in") | (False, "out"): return incoming()
      case _:                             return iter(())
  ```

- Avoid `A if B else C`: the two outcomes sit on opposite sides. Write parallel `if`/`else` lines
  with the bodies aligned, on the same line when short. Repeating yourself for clarity is fine.

  ```py
  if (self.descending): return -value
  else:                 return +value
  ```

- Wrap boolean expressions in parentheses: `forward = (hop.source in env)`.
- Break a long condition over lines, wrapped in one pair of parentheses. Each `and` starts a line
  that lines up with the `if`, and an `or` stays on the line it belongs to:

  ```py
  if ((A or B)
  and (C or D)
  and (E or F)):
      do_something()
  ```

- Use `empty(items)` instead of `not items` when testing whether a collection has items, and
  `is_in(x, items)` to test membership by identity (`is`). Both are in `volve.fire.helpers`.
- Do not lean on truthiness for defaults either (`filters or {}`): match `None` explicitly.

## Loops and iteration

- Avoid `for` loops when possible: prefer `any`, `all`, comprehensions, `reduce`, and lazy
  iterables such as generator expressions and `itertools.chain`. A loop whose body only has a
  side effect (adding to a graph or an index, a check that raises) is fine; keep it on one line
  when short: `for name in names: g.add_node(name, "User")`.
- Name the offending value with the walrus operator when a check fails:

  ```py
  if any((bad := option) not in Scalar for option in options):
      raise TypeError(f"membership options must be scalar values, got {bad!r}")
  ```

- In tests, give each case its own `@pytest.mark.parametrize` value instead of looping over cases.
- `yield` is fine in recursive walks, where a lazy iterable would be harder to follow.
- Prefer a list when unpacking items only to iterate over them (`[*a, *b]`); keep tuples for
  values that must not change.
