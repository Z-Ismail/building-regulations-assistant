"""The page's server, with a made-up search and saved replies."""

import json
import re

import pytest
from fastapi.testclient import TestClient
from test_assistant import BALCONY, GOOD, Pages, Script, searches

from regs import web
from regs.assistant import Tools
from regs.sources import documents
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
    assert [e["step"] for e in events] == ["found"]
    assert events[0]["pages"][0]["document"] == "K"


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
    form = {"Content-Type": "text/plain"}  # what another website could send without asking
    assert page.post("/ask", content='{"question": "hello"}', headers=form).status_code == 422


def test_the_house_asks_exactly_the_questions_with_saved_replies(client):
    house = client(Saved()).get("/files/house.js").text
    asked = re.findall(r'^    ask: "(.+)",$', house, re.MULTILINE)
    assert sorted(asked) == sorted(Saved().questions)


def test_every_saved_reply_cites_a_real_guide():
    codes = {d.code for d in documents()}
    points = [p for reply in Saved().replies.values() for p in reply.get("points", [])]
    assert points and all(p["page"].split()[0] in codes for p in points)
