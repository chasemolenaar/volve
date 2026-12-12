"""The examples/friends.py script runs and prints the expected rows."""

import pathlib
import runpy

import pytest


def test_friends_prints_the_expected_rows(capsys: pytest.CaptureFixture[str]) -> None:
    runpy.run_path(str(pathlib.Path(__file__).resolve().parent.parent / "examples" / "friends.py"))
    output = capsys.readouterr().out
    assert "'friendsOfAFriend': ['Carol', 'Dave', 'Bob', 'Erin']" in output
    assert "{'name': 'Erin', 'age': 52}" in output
