"""Every file in examples/ runs."""

import contextlib
import io
import pathlib
import runpy

import pytest

EXAMPLES = sorted((pathlib.Path(__file__).resolve().parent.parent / "examples").glob("*.py"))


@pytest.mark.parametrize("path", EXAMPLES, ids=[p.name for p in EXAMPLES])
def test_example_runs(path):
    with contextlib.redirect_stdout(io.StringIO()):
        runpy.run_path(str(path))
