import pathlib
import runpy


def test_friends_prints_the_expected_rows(capsys):
    runpy.run_path(str(pathlib.Path(__file__).resolve().parent.parent / "examples" / "friends.py"))
    output = capsys.readouterr().out
    assert "'friendsOfAFriend': ['Carol', 'Dave', 'Bob', 'Erin']" in output
    assert "{'name': 'Erin', 'age': 52}" in output
