"""The search itself, on a few made-up passages in a throwaway Postgres schema."""

import datetime as dt

import numpy as np
import psycopg
import pytest

from regs import store
from regs.passages import Passage


class Vectors:
    """Stands in for the embedding model: each text points along the axis of its first match."""

    topics = ("railing", "guarding", "drain", "alarm")

    def question(self, text):
        same = {"railing": "guarding"}
        found = next((t for t in self.topics if t in text.lower()), "alarm")
        return np.eye(384)[self.topics.index(same.get(found, found))]

    def passages(self, texts):
        return np.array([self.question(text) for text in texts])


class LastFirst:
    def scores(self, question, texts):
        return np.arange(len(texts))


def passage(id, text, start=None, end=None):
    return Passage(
        id=id, document="K", page="1", pdf_page=1, kind="text", refs=[], heading="",
        text=text, effective_from=start, effective_until=end,
    )  # fmt: skip


@pytest.fixture
def search():
    try:
        connection = store.connect()
    except psycopg.OperationalError:
        pytest.skip("needs Postgres")
    connection.execute("DROP SCHEMA IF EXISTS test CASCADE; CREATE SCHEMA test")
    connection.execute("SET search_path = test, public")
    connection.execute("CREATE TABLE passages (LIKE public.passages INCLUDING ALL)")
    connection.execute("CREATE TABLE words (LIKE public.words INCLUDING ALL)")
    made = [
        passage("guard", "Guarding should be 1100mm high"),
        passage("drain", "The drain should fall at 1:40"),
        passage("old", "One alarm on each storey", end="2029-09-01"),
        passage("new", "One alarm in each room", start="2029-09-02"),
    ]
    store.load(connection, made, Vectors())
    yield store.Search(connection, Vectors(), LastFirst())
    connection.execute("DROP SCHEMA test CASCADE")
    connection.close()


def ids(hits):
    return [hit.id for hit in hits]


def test_meaning_finds_what_different_words_miss(search):
    assert ids(search("railing", mode="words")) == []
    assert ids(search("railing", mode="meaning"))[0] == "guard"


@pytest.mark.parametrize("mode", store.MODES)
def test_only_rules_in_force_on_the_day_are_found(search, mode):
    before = ids(search("alarm", mode=mode, day=dt.date(2029, 9, 1)))
    after = ids(search("alarm", mode=mode, day=dt.date(2029, 9, 2)))
    assert "old" in before and "new" not in before
    assert "new" in after and "old" not in after


def test_the_reranker_has_the_last_word(search):
    fused = ids(search("drain", mode="both"))
    assert ids(search("drain", mode="reranked")) == fused[::-1]


def test_fusion_prefers_what_both_searches_found():
    assert list(store.fuse([["a", "b"], ["c", "b"]])) == ["b", "a", "c"]
