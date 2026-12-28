import sys
from pathlib import Path

from regs.questions import Question

sys.path.insert(0, str(Path(__file__).parent.parent / "evals"))
from answers import marks  # noqa: E402

BALCONY = Question(
    id="X", kind="drafted", question="?", locked=False, evidence=[["K 24"]], keys=["1100mm"]
)
FENCE = Question(id="Y", kind="unanswerable", question="?", locked=False)


def said(text, page="24"):
    return [{"text": text, "document": "K", "page": page}]


def test_the_figure_and_the_page_must_both_be_right():
    assert marks(BALCONY, "answered", said("1.1m high"), ["K 24"])["right"]
    assert not marks(BALCONY, "answered", said("900mm high"), ["K 24"])["right"]
    assert not marks(BALCONY, "answered", said("1100mm high", page="25"), ["K 24"])["right"]


def test_no_answer_is_wrong_when_there_is_one_and_right_when_there_is_not():
    assert not marks(BALCONY, "not covered", [], ["K 24"])["right"]
    assert marks(FENCE, "not covered", [], [])["right"]
    assert not marks(FENCE, "answered", said("2m"), [])["right"]
