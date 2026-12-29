"""The steps from question to answer, with made-up replies instead of a language model."""

import json

import anthropic
import httpx2
import pytest

from regs.assistant import Draft, Point, Searches, Tools, answer
from regs.language import Claude, NoAnswer, Usage
from regs.store import Hit


def hit(id, text):
    document, page = id.split("-p")
    return Hit(
        id=id, document=document, page=page, pdf_page=1, kind="table", refs=[], heading="",
        text=text,
    )  # fmt: skip


BALCONY = hit("K-p24", "Stairs, landings | 900mm\nExternal balconies | 1100mm")
WINDOW = hit("L1-p25", "Windows | 1.4 W/(m2.K)")


class Pages:
    """A search that knows which words lead to which passage."""

    names = {"K": "Protection from falling", "L1": "Conservation of fuel"}

    def __init__(self, **pages):
        self.pages, self.asked = pages, []

    def __call__(self, question, limit, day):
        self.asked.append(question)
        return [page for word, page in self.pages.items() if word in question]

    def whole(self, hit):
        return hit


class Script:
    """Gives the next made-up reply, and keeps what it was sent."""

    def __init__(self, *replies):
        self.replies, self.sent, self.usage = list(replies), [], Usage()

    def ask(self, instructions, message, shape):
        self.sent.append(message)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        assert isinstance(reply, shape)
        return reply


def searches(*texts):
    return Searches(searches=list(texts))


def draft(*points):
    made = [Point(text=t, passage=p, quote=q) for t, p, q in points]
    return Draft(covered=True, points=made, missing="")


def nothing(missing="no such rule"):
    return Draft(covered=False, points=[], missing=missing)


GOOD = draft(("It should be 1100mm high.", 1, "External balconies | 1100mm"))


def test_an_answer_comes_with_its_page():
    script = Script(searches("guarding height balcony"), GOOD)
    result = answer("How high should a railing be?", Tools(Pages(guarding=BALCONY), script))
    assert result["outcome"] == "answered"
    assert (result["answer"][0].document, result["answer"][0].page) == ("K", "24")


def test_both_halves_of_a_question_are_searched_for():
    pages = Pages(guarding=BALCONY, window=WINDOW)
    script = Script(
        searches("guarding height", "window U-value"),
        draft(("1100mm.", 1, "1100mm"), ("1.4 W/(m2.K).", 2, "1.4 W/(m2.K)")),
    )
    result = answer("Railing and glazing?", Tools(pages, script))
    assert [s.document for s in result["answer"]] == ["K", "L1"]


def test_it_rewords_and_searches_once_more_before_giving_up():
    pages = Pages(guarding=BALCONY)
    script = Script(searches("railing"), nothing(), searches("guarding"), GOOD)
    result = answer("How high should a railing be?", Tools(pages, script))
    assert result["outcome"] == "answered"
    assert "railing" in script.sent[2] and "no such rule" in script.sent[2]


def test_a_part_without_an_answer_is_named():
    half = GOOD.model_copy(update={"missing": "how thick the glass must be"})
    script = Script(searches("guarding"), nothing("the glass"), searches("glass"), half)
    result = answer("How high is a railing, and how thick?", Tools(Pages(guarding=BALCONY), script))
    assert result["outcome"] == "answered" and result["missing"] == "how thick the glass must be"
    assert "last try" in script.sent[3] and "last try" not in script.sent[1]


def test_it_says_so_when_the_guides_have_no_answer():
    script = Script(searches("fence"), nothing(), searches("boundary"), nothing())
    result = answer("How high can my fence be?", Tools(Pages(), script))
    assert result["outcome"] == "not covered" and result["answer"] == []


@pytest.mark.parametrize(
    "bad",
    [
        draft(("It should be 1200mm high.", 1, "External balconies | 1100mm")),  # wrong figure
        draft(("It should be 1100mm high.", 1, "Balconies must be 1100mm")),  # invented quote
        draft(("It should be 1100mm high.", 7, "1100mm")),  # no such passage
    ],
)
def test_an_answer_that_fails_the_check_is_never_shown(bad):
    script = Script(searches("guarding"), bad, bad)
    result = answer("How high should a railing be?", Tools(Pages(guarding=BALCONY), script))
    assert result["outcome"] == "withheld" and result["answer"] == []


def test_a_failed_answer_is_written_again_knowing_what_was_wrong():
    bad = draft(("It should be 1200mm high.", 1, "External balconies | 1100mm"))
    pages = Pages(guarding=BALCONY)
    script = Script(searches("guarding"), bad, GOOD)
    result = answer("How high should a railing be?", Tools(pages, script))
    assert result["outcome"] == "answered" and result["round"] == 2
    assert "not in any passage it cited: 1200" in script.sent[2]
    assert len(pages.asked) == 2  # the question and one search, and no second search


def test_a_point_may_compare_figures_from_two_cited_pages():
    both = ("Railings need 1100mm, but windows 1.4 W/(m2.K).", 1, "External balconies | 1100mm")
    window = ("Windows need 1.4 W/(m2.K).", 2, "1.4 W/(m2.K)")
    tools = lambda *points: Tools(  # noqa: E731
        Pages(guarding=BALCONY, window=WINDOW),
        Script(searches("guarding", "window"), draft(*points), draft(*points)),
    )
    assert answer("Compare them", tools(both, window))["outcome"] == "answered"
    assert answer("Compare them", tools(both))["outcome"] == "withheld"


def test_a_figure_from_the_question_may_be_repeated():
    reply = draft(("No, 950mm is too low: it should be 1100mm.", 1, "External balconies | 1100mm"))
    script = Script(searches("guarding"), reply)
    result = answer("Is 950mm enough for a railing?", Tools(Pages(guarding=BALCONY), script))
    assert result["outcome"] == "answered"


def test_the_name_of_a_guide_is_not_a_figure():
    for name, outcome in (("Approved Document L2", "answered"), ("a 2 m wall", "withheld")):
        reply = draft((f"It should be 1100mm high, not as in {name}.", 1, "1100mm"))
        script = Script(searches("guarding"), reply, reply)
        result = answer("How high should a railing be?", Tools(Pages(guarding=BALCONY), script))
        assert result["outcome"] == outcome


def test_a_failed_plan_still_searches_for_the_question():
    script = Script(NoAnswer("cut off"), GOOD)
    result = answer("How high is guarding?", Tools(Pages(guarding=BALCONY), script))
    assert result["outcome"] == "answered"


def claude(reply, stop="end_turn", seen=None, **options):
    def respond(request):
        if seen is not None:
            seen.append(json.loads(request.content))
        return httpx2.Response(
            200,
            json={
                "id": "msg_1", "type": "message", "role": "assistant", "model": "test",
                "content": [{"type": "text", "text": reply}], "stop_reason": stop,
                "stop_sequence": None,
                "usage": {"input_tokens": 1_000_000, "output_tokens": 1_000_000},
            },
        )  # fmt: skip

    http = httpx2.Client(transport=httpx2.MockTransport(respond))
    return Claude(client=anthropic.Anthropic(api_key="made-up", http_client=http), **options)


def test_the_reply_is_read_into_its_shape_and_the_cost_added_up():
    seen = []
    model = claude('{"searches": ["guarding"]}', seen=seen)
    assert model.ask("instructions", "question", Searches).searches == ["guarding"]
    assert model.usage.dollars == pytest.approx(0.60)
    assert seen[0]["output_config"]["effort"] == "medium"
    assert seen[0]["output_config"]["format"]["type"] == "json_schema"


def test_it_stops_at_the_budget():
    model = claude('{"searches": []}', budget=0.5)
    model.ask("instructions", "question", Searches)
    with pytest.raises(RuntimeError, match="budget"):
        model.ask("instructions", "question", Searches)


@pytest.mark.parametrize("reply, stop", [('{"searches": ["gua', "max_tokens"), ("{}", "refusal")])
def test_an_unusable_reply_is_not_an_answer_but_is_paid_for(reply, stop):
    model = claude(reply, stop)
    with pytest.raises(NoAnswer):
        model.ask("instructions", "question", Searches)
    assert model.usage.dollars > 0
