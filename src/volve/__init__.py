"""Top level library objects"""

from .air.agex import Agex, AgexResult
from .air.logex import Logex
from .air.pod import Pod
from .air.nom import Nom
from .air.oh import Oh, o
from .earth.nest import Indexer, IndexPath, MultiDimensional
from .earth.tree_unpack import Tree

__version__ = "0.0.1"  # the package version; pyproject.toml reads it from here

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
