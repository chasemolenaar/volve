"""volve: queries written with Python operators.

AIR, pattern matching (volve.air):
    Nom      `_ = Nom()`, a placeholder: `(_ > 1) & (_ < 5)` builds a Logex
    Logex    a predicate tree; `value == logex` tests it; combine with & | ^ ~
    Pod      a Logex leaf that wraps any one-argument function
    Agex     a pattern over a list: `Agex([1, o, ...]) == [1, 2, 3]`
    o        matches any one non-None item (Oh is its class)
    AgexResult  what `agex == items` returns: one bool per item

EARTH, nested data (volve.earth):
    MultiDimensional  `J = MultiDimensional(data)`; `J['a', :, 'b']` queries it
    Indexer / IndexPath  `volve.earth.nest._` builds paths and filters: `_['age'] > 18`
    Tree      `[*+Tree(data)]` lists every path, `[*-Tree(data)]` every leaf

On a volve pattern, `==` means "matches", not "is the same object".
"""

from .air.agex import Agex, AgexResult
from .air.logex import Logex
from .air.nom import Nom
from .air.oh import Oh, o
from .air.pod import Pod
from .earth.nest import Indexer, IndexPath, MultiDimensional
from .earth.tree_unpack import Tree

__all__ = [
    "Agex",
    "AgexResult",
    "Indexer",
    "IndexPath",
    "Logex",
    "MultiDimensional",
    "Nom",
    "o",
    "Oh",
    "Pod",
    "Tree"
]

