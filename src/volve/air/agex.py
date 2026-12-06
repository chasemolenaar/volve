# AGEX

from itertools import groupby
from .oh import Oh, o


def _is_sequence(obj) -> bool:
    return hasattr(obj, "__len__") and hasattr(obj, "__getitem__") and not isinstance(obj, dict)


class Agex:
    """Array pattern. `Agex(pattern) == items` returns an Agex of bools, one
    per item (call it to get a plain list), or False when items cannot fit
    the pattern's shape. `o` matches one non-None item; `...` matches a run."""
    def __init__(self, obj):
        self.obj = obj

    def __call__(self, *args, **kwargs):
        if not args and not kwargs:
            # TODO: for nested Ages; Agex containing Digex
            return [i for i in self.obj]

    def __eq__(self, other):
        if isinstance(other, Agex):
            return self.obj == other.obj

        if isinstance(other, Oh):
            return self.obj is not None

        if not _is_sequence(other):
            return NotImplemented

        # Variable-length wildcards first, so a pattern mixing `o` and `...` works
        if any(ob is ... for ob in self.obj):
            return self._match_wild(other)

        if len(self.obj) != len(other):
            return False

        return Agex([bool(ob == item) for ob, item in zip(self.obj, other)])

    def __ne__(self, other):
        result = self.__eq__(other)
        if result is NotImplemented:
            return result
        if isinstance(result, Agex):
            return Agex([not r for r in result.obj])
        return not result

    def _match_wild(self, other):
        # [1, ..., 4, ..., 7] -> [[1], [4], [7]]
        pieces = [list(g) for is_ellipsis, g in groupby(self.obj, lambda ob: ob is ...) if not is_ellipsis]
        if self.obj[0] is ...:
            pieces.insert(0, [])
        if self.obj[-1] is ...:
            pieces.append([])

        head, *middle, tail = pieces
        n = len(other)
        needed = sum(map(len, pieces))
        if needed > n:
            return False  # too few items to fit the fixed parts of the pattern

        lo, hi = len(head), n - len(tail)  # the region the middle pieces and *o's share
        k = len(middle)

        # wild[i] = number of positions in other[:i] that *o would match (non-None)
        # TODO: just have as a value
        wild = [0]
        for item in other:
            wild.append(wild[-1] + (o == item))

        def piece_score(i, s):
            return sum(bool(p == other[s + j]) for j, p in enumerate(middle[i]))

        # min space pieces i.. still need
        rest = [0] * (k + 1)
        for i in range(k - 1, -1, -1):
            rest[i] = rest[i + 1] + len(middle[i])

        # best[i][pos]: max Trues from placing middle[i:] somewhere in other[pos:hi]
        # choice[i][pos]: the start index chosen for middle[i]
        best = [[0] * (hi + 1) for _ in range(k + 1)]
        choice = [[None] * (hi + 1) for _ in range(k)]
        for pos in range(lo, hi + 1):
            best[k][pos] = wild[hi] - wild[pos]  # everything left goes to *o

        for i in range(k - 1, -1, -1):
            for pos in range(lo, hi - rest[i] + 1):
                top, top_s = -1, None
                for s in range(pos, hi - rest[i] + 1):
                    score = (wild[s] - wild[pos]) + piece_score(i, s) + best[i + 1][s + len(middle[i])]
                    if score > top:  # strict > keeps the leftmost placement on ties
                        top, top_s = score, s
                best[i][pos], choice[i][pos] = top, top_s #type:ignore

        # Rebuild the result from the chosen placements
        result = [o == item for item in other]  # default: covered by *o
        for j, p in enumerate(head):
            result[j] = bool(p == other[j])
        for j, p in enumerate(tail):
            result[hi + j] = bool(p == other[hi + j])
        pos = lo
        for i in range(k):
            s = choice[i][pos]
            for j, p in enumerate(middle[i]):
                result[s + j] = bool(p == other[s + j])  # type: ignore
            pos = s + len(middle[i]) #type:ignore

        return Agex(result)

    def __repr__(self):
        return f"{self.obj!r}"

