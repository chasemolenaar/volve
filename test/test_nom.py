"""Noms build Pods that also remember their operator and operand."""

import pytest

from volve import Nom, Pod

_ = Nom()


@pytest.mark.parametrize(
    "pod, yes, no, text",
    [(_ < 5, 4, 5, "(_ < 5)"), (_ <= 5, 5, 6, "(_ <= 5)"), (_ > 5, 6, 5, "(_ > 5)"), (_ >= 5, 5, 4, "(_ >= 5)")],
)
def test_nom_comparisons_build_pods(pod: Pod, yes: int, no: int, text: str) -> None:
    for each in (pod, pod.copy()):
        assert isinstance(each, Pod) and repr(each) == text
        assert each(yes) is True and each(no) is False
        assert (each == yes) is True and (each != yes) is False


def test_noms_combine() -> None:
    child, senior = _ < 18, _ > 65
    assert (child | senior)(5) and not (child | senior)(40) and (~(child | senior))(40)
    assert repr(~(child & senior)) == "~(_ < 18) & (_ > 65)"
