from collections import Counter

from regs.questions import Question, marks, read
from regs.sources import documents
from regs.store import fuse


def asked(*evidence):
    return Question("X", "drafted", "?", False, evidence=[list(e) for e in evidence])


def test_any_listed_page_will_do():
    assert marks(asked(["K 24", "K 25"]), ["H 1", "K 25"]) == {"found": 1, "first": 0, "rank": 0.5}


def test_a_question_that_needs_two_pages_is_only_found_with_both():
    both = asked(["O 13"], ["K 24"])
    assert marks(both, ["O 13", "O 12"])["found"] == 0
    assert marks(both, ["K 24", "O 13"])["first"] == 1


def test_pages_past_the_limit_do_not_count():
    assert marks(asked(["K 24"]), ["H 1"] * 8 + ["K 24"])["found"] == 0


def test_a_passage_in_both_lists_beats_one_at_the_top_of_a_single_list():
    assert list(fuse([["a", "b"], ["c", "b"]]))[0] == "b"


def test_the_question_file_is_complete():
    questions = read() + read(locked=True)
    known = {d.code for d in documents()}
    assert len({q.id for q in questions}) == len(questions) == 120
    assert Counter(q.locked for q in questions)[True] == 40
    for q in questions:
        assert (q.kind == "unanswerable") == (not q.evidence)
        assert all(page.split()[0] in known for pages in q.evidence for page in pages)
