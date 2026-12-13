"""Agex (array expressions): regex-like patterns over lists.

    Agex([1, o, 3]) == [1, 2, 3]          # o   : any one non-None item
    Agex([1, ..., 7]) == [1, 2, 3, 7]     # ... : a run of zero or more non-None items
    Agex([[1, ...], o]) == [[1, 2], 5]    # patterns nest inside lists and tuples

`==` returns an AgexResult (an Agex of bools, one per item). Call it, `result()`,
for a plain list. As a bool it answers "did every item match?". When the items
cannot fit the pattern's shape, every item is False and `result.fits` is False.
Anything that isn't a sequence (a number, a dict, an iterator) doesn't fit.

`!=` gives the item-wise negation, and as a bool it answers "was it not a full
match?", so `if pattern != items:` is always `not (pattern == items)`.

Strings are single values, as they are in MultiDimensional: `Agex(['a', 'b'])`
does not match `'ab'`. Match the characters with `Agex([...]) == list(word)`.
"""

from __future__ import annotations

from array import array
from collections.abc import Callable, Iterable, Mapping, Set
from itertools import groupby
from typing import Any

from .._sequence import ATOMIC
from .._sequence import is_sequence as _is_sequence
from .oh import o


def _not_none(item: object) -> bool:
    """What `o == item` means, and what `...` asks of each item it covers."""
    return item is not None


def _matcher(pattern: object) -> Callable[[object], bool]:
    """A test for one pattern element against one item, built once per match.

    Sequence patterns match recursively, so a nested list pattern can match a
    nested numpy array (and vice versa)."""
    if pattern is o:
        return _not_none
    if _is_sequence(pattern):
        sub = Agex(pattern)

        def match_sequence(item: object) -> bool:
            """Match a nested sequence item against the nested pattern."""
            return _is_sequence(item) and bool(sub == item)
        return match_sequence

    def match_value(item: object) -> bool:
        """Match one item against a plain value or a Logex such as `_ > 1`."""
        result = pattern == item  # errors from a Logex pattern propagate
        try:
            return bool(result)
        except TypeError:  # pandas' NA: a missing value is no match
            return False
        except ValueError:
            # An array or Series compares item by item and has no single truth value.
            # A plain value never equals a whole container: `1 == [1, 2]` is False.
            if hasattr(result, "__len__"):
                return False
            raise
    return match_value


class Agex:
    # numpy and pandas would otherwise compare `array == agex` element by element
    # themselves. These make them return NotImplemented, so Python asks Agex.
    __array_ufunc__ = None
    __pandas_priority__ = 5000

    def __init__(self, obj: Iterable[Any]) -> None:
        if isinstance(obj, (*ATOMIC, Mapping, Set)):
            hint = " For the characters of a string use Agex(list('abc'))." if isinstance(obj, ATOMIC) else ""
            raise TypeError(f"Agex takes a list of pattern items, not a {type(obj).__name__}.{hint}")
        self.obj: list[Any] = list(obj)  # copy, so later changes to the caller's list don't leak in

    def __call__(self, *args: object, **kwargs: object) -> list[Any]:
        """Return the pattern (or, on an AgexResult, the bools) as a plain list."""
        if args or kwargs:
            raise TypeError("Agex() takes no arguments; call it with () to get a plain list")
        # TODO: for nested Ages; Agex containing Digex
        return list(self.obj)

    def __eq__(self, other: object) -> AgexResult:  # type: ignore[override]
        """Match `other`, a list, tuple or other sequence; returns an AgexResult."""
        if isinstance(other, Agex):
            other = other.obj

        if not _is_sequence(other):
            return AgexResult([], fits=False)
        other = list(other)  # positions, not labels (a pandas Series indexes by label)

        # Variable-length wildcards first, so a pattern mixing `o` and `...` works
        if any(ob is ... for ob in self.obj):
            return self._match_wild(other)

        if len(self.obj) != len(other):
            return AgexResult([False] * len(other), fits=False)

        return AgexResult([_matcher(p)(item) for p, item in zip(self.obj, other)])

    def __ne__(self, other):
        result = self.__eq__(other)
        if result is NotImplemented:
            return result
        return ~result

    def _match_wild(self, other):
        # [1, ..., 4, ..., 7] -> head [1], middle [[4]], tail [7], each element as a matcher
        pieces = [[_matcher(p) for p in g] for is_ellipsis, g in groupby(self.obj, lambda ob: ob is ...)
                  if not is_ellipsis]
        if self.obj[0] is ...:
            pieces.insert(0, [])
        if self.obj[-1] is ...:
            pieces.append([])

        head, *middle, tail = pieces
        n = len(other)
        if sum(map(len, pieces)) > n:
            return AgexResult([False] * n, fits=False)  # too few items for the fixed parts

        lo, hi = len(head), n - len(tail)  # the region the middle pieces and ...'s share
        k = len(middle)

        # wild[i] = number of items in other[:i] that `...` would match (non-None)
        wild = [0]
        for item in other:
            wild.append(wild[-1] + (item is not None))

        # rest[i] = space that middle[i:] still needs
        rest = [0] * (k + 1)
        for i in range(k - 1, -1, -1):
            rest[i] = rest[i + 1] + len(middle[i])

        # best[pos] = most Trues from placing middle[i:] somewhere in other[pos:hi]
        #           = max over start s >= pos of (wild[s] - wild[pos]) + score(i, s) + next_best[s + m]
        # The -wild[pos] term doesn't depend on s, so scanning s right-to-left with a running
        # maximum gives every pos in one pass: O(len(other) * len(pattern)) overall.
        neg = float("-inf")
        next_best = [neg] * (hi + 1)
        for pos in range(lo, hi + 1):
            next_best[pos] = wild[hi] - wild[pos]  # everything left goes to `...`

        # choice[i][pos] = start chosen for middle[i] when free from pos (-1: unreachable).
        # This table is the one part that grows with len(middle) * len(other), so it is
        # stored as compact 4-byte ints rather than a list of Python objects.
        choice: list[array[int]] = []
        for i in range(k - 1, -1, -1):
            piece, m = middle[i], len(middle[i])
            best: list[float] = [neg] * (hi + 1)
            pick = array("i", [-1]) * (hi + 1)
            top, top_s = neg, -1
            first = piece[0]
            for s in range(hi - rest[i], lo - 1, -1):
                score: int = first(other[s])
                if m > 1:
                    score += sum(f(other[s + j]) for j, f in enumerate(piece) if j)
                value = wild[s] + score + next_best[s + m]
                if value >= top:  # >= while scanning leftwards keeps the leftmost start on ties
                    top, top_s = value, s
                best[s], pick[s] = top - wild[s], top_s
            next_best = best
            choice.append(pick)
        choice.reverse()

        # Rebuild the result from the chosen placements
        result = [item is not None for item in other]  # default: covered by `...`
        for j, f in enumerate(head):
            result[j] = f(other[j])
        for j, f in enumerate(tail):
            result[hi + j] = f(other[hi + j])
        pos = lo
        for i in range(k):
            start = choice[i][pos]  # every reachable pos was given a start above
            for j, f in enumerate(middle[i]):
                result[start + j] = f(other[start + j])
            pos = start + len(middle[i])

        return AgexResult(result)

    def __repr__(self) -> str:
        return f"{self.obj!r}"


class AgexResult(Agex):
    """Per-item results of matching an Agex.

    bool(result) is True only if the items fit the pattern and every item matched,
    so `if pattern == items:` and `items in [pattern]` behave as expected.
    The result of `!=` is True as a bool when that is not the case.
    """
    def __init__(self, obj, fits=True, negated=False):
        super().__init__(obj)
        self.fits = fits
        self.negated = negated  # True for the result of `!=` (or `~`)

    def __bool__(self):
        if self.negated:  # "not a full match"
            return not self.fits or any(self.obj)
        return self.fits and all(self.obj)

    def __invert__(self):
        # Item-wise negation. When the pattern doesn't fit, every item was a
        # mismatch, so every negated item is True.
        return AgexResult([not v for v in self.obj], fits=self.fits, negated=not self.negated)

    def __repr__(self):
        return f"{self.obj!r}" if self.fits else f"{self.obj!r} (pattern does not fit)"
