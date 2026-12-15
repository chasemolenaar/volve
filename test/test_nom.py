"""Noms build Pods that also remember their operator and operand."""

import pytest

from volve import Nom, Pod

_ = Nom()


@pytest.mark.parametrize("copied", [False, True])
@pytest.mark.parametrize(
    "pod, yes, no, text",
    [(_ < 5, 4, 5, "(_ < 5)"), (_ <= 5, 5, 6, "(_ <= 5)"), (_ > 5, 6, 5, "(_ > 5)"), (_ >= 5, 5, 4, "(_ >= 5)")],
)
def test_nom_comparisons_build_pods(pod: Pod, yes: int, no: int, text: str, copied: bool) -> None:
    # A copy must behave exactly like the original
    if (copied): pod = pod.copy()
    assert isinstance(pod, Pod) and repr(pod) == text
    assert pod(yes) is True and pod(no) is False
    assert (pod == yes) is True and (pod != yes) is False


def test_noms_combine() -> None:
    child, senior = _ < 18, _ > 65
    assert (child | senior)(5) and not (child | senior)(40) and (~(child | senior))(40)
    assert repr(~(child & senior)) == "~(_ < 18) & (_ > 65)"
