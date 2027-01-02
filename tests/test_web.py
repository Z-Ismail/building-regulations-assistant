"""The page's server, with a made-up search and saved replies."""

import json
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from fastapi.testclient import TestClient
from test_assistant import BALCONY, GOOD, Pages, Script, searches

from regs import web
from regs.assistant import Tools
from regs.sources import documents
from regs.store import Hits
from regs.web.saved import Saved

QUESTION = "How high should the railing on my balcony be?"
PAGE = BALCONY.text.replace("External balconies", "External balconies, including Juliette")


@pytest.fixture
def client(tmp_path):
    def with_model(language, **pages):
        return TestClient(web.create(Tools(Pages(**pages), language), tmp_path))

    return with_model


def ask(client, question):
    reply = client.post("/ask", json={"question": question})
    return [json.loads(line) for line in reply.text.splitlines()]


def test_each_step_is_sent_and_then_the_answer(client):
    script = Script(searches("guarding"), GOOD)
    events = ask(client(script, guarding=BALCONY), "How high is a railing?")
    assert [e["step"] for e in events] == ["plan", "search", "write", "check", "done"]
    assert events[-1]["points"][0]["page"] == "24" and events[-1]["dollars"] == 0


def test_a_saved_reply_finds_its_page_in_the_live_search(client):
    page = type(BALCONY)(**vars(BALCONY) | {"text": PAGE})
    events = ask(client(Saved(), guarding=page), QUESTION)
    assert events[-1]["outcome"] == "answered"


def test_without_a_saved_reply_only_the_pages_are_shown(client):
    events = ask(client(Saved(), guarding=BALCONY), "What is guarding?")
    assert [e["step"] for e in events] == ["search", "found"]
    assert events[0]["read"] == events[0]["close"] == [["K", 1]]
    assert events[1]["pages"][0]["document"] == "K"


def test_reaching_the_budget_is_explained(client):
    script = Script(RuntimeError("stopped at the $1.00 budget"))
    events = ask(client(script), "How high is a railing?")
    assert events[-1] == {"step": "error", "why": "stopped at the $1.00 budget"}


def test_only_this_computer_and_known_pages_are_served(client):
    page = client(Saved())
    assert page.get("/").status_code == 200
    assert page.get("/", headers={"Host": "example.com"}).status_code == 400
    assert page.get("/guide/K/34").status_code == 404  # not downloaded here
    assert page.get("/guide/..%2Fsecret/1").status_code == 404
    assert page.get("/marks/K/34").status_code == page.get("/marks/Z/1").status_code == 404
    assert page.get("/wall.webp").status_code == 404
    form = {"Content-Type": "text/plain"}  # what another website could send without asking
    assert page.post("/ask", content='{"question": "hello"}', headers=form).status_code == 422


def test_the_public_page_answers_only_at_its_own_address_and_for_free(tmp_path):
    tools = Tools(Pages(guarding=BALCONY), Saved())
    page = TestClient(web.create(tools, tmp_path, public=["*.example.com"]))
    assert page.get("/", headers={"Host": "regs.example.com"}).status_code == 200
    assert page.get("/", headers={"Host": "example.org"}).status_code == 400
    with pytest.raises(ValueError, match="spend money"):
        web.create(Tools(Pages(), Script()), tmp_path, public=["example.com"])


class Stuck(Pages):
    """A search that waits until it is let go."""

    def __init__(self):
        super().__init__(guarding=BALCONY)
        self.begun, self.go = Event(), Event()

    def __call__(self, *given, **options):
        self.begun.set()
        self.go.wait(5)
        return super().__call__(*given, **options)


def test_a_full_page_says_so_instead_of_hanging(tmp_path):
    pages = Stuck()
    page = TestClient(web.create(Tools(pages, Saved()), tmp_path, at_once=1, patience=0.05))
    with ThreadPoolExecutor(1) as other:
        first = other.submit(ask, page, "What is guarding?")
        pages.begun.wait(5)
        assert ask(page, "What is guarding?") == [{"step": "error", "why": web.BUSY}]
        pages.go.set()
        assert first.result()[-1]["step"] == "found"
    assert ask(page, "What is guarding?")[-1]["step"] == "found"  # its turn was given back


def test_a_failure_is_explained_and_gives_its_turn_back(tmp_path):
    class Failing(Pages):
        def __call__(self, *given, **options):
            raise RuntimeError("the database went away")

    page = TestClient(web.create(Tools(Failing(), Saved()), tmp_path, at_once=1, patience=0.05))
    for _ in range(2):
        assert ask(page, "What is guarding?") == [{"step": "error", "why": web.BROKEN}]


@pytest.mark.parametrize(("ready", "status"), [(True, 200), (False, 503)])
def test_health_follows_the_database(tmp_path, ready, status):
    pages = Pages()
    pages.ready = lambda: ready
    page = TestClient(web.create(Tools(pages, Saved()), tmp_path))
    assert page.get("/health").status_code == status


def test_the_page_offers_every_question_with_a_saved_reply(client):
    start = client(Saved()).get("/start").json()
    assert [e["question"] for e in start["examples"]] == Saved().questions
    assert all(e["label"] for e in start["examples"])


def test_every_page_of_every_guide_has_its_own_place_on_the_house(client):
    guides = client(Saved()).get("/start").json()["guides"].values()
    places = [n for g in guides for n in range(g["first"], g["first"] + g["pages"])]
    assert places == list(range(1625))


def test_the_pages_that_came_close_are_sent_with_those_that_were_read(client):
    class Close(Pages):
        def __call__(self, *given, **options):
            hits = Hits(super().__call__(*given, **options))
            hits.close = frozenset({("K", 1), ("B1", 7)})
            return hits

    script = Script(searches("guarding"), GOOD)
    with_close = Tools(Close(guarding=BALCONY), script)
    event = next(
        e for e in web.events("How high is a railing?", with_close) if e["step"] == "search"
    )
    assert (event["read"], event["close"]) == ([("K", 1)], [("B1", 7), ("K", 1)])


def test_every_saved_reply_cites_a_real_guide():
    codes = {d.code for d in documents()}
    points = [p for reply in Saved().replies.values() for p in reply.get("points", [])]
    assert points and all(p["page"].split()[0] in codes for p in points)
