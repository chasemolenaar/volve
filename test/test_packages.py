"""volve.air and volve.earth are regular packages, not namespace packages.

Without an __init__.py, Python treats a folder as a namespace package, which
another installed distribution with a volve/air folder could merge into.
"""
import importlib

import pytest


@pytest.mark.parametrize("name", ["volve.air", "volve.earth"])
def test_subpackage_has_an_init_file(name: str) -> None:
    module = importlib.import_module(name)
    assert module.__file__ is not None
    assert module.__file__.endswith("__init__.py")
    assert module.__doc__
