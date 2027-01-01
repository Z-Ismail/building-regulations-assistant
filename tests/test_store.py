"""The search itself, on a few made-up passages in a throwaway Postgres schema."""

import datetime as dt
from concurrent.futures import ThreadPoolExecutor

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


def passage(id, text, start=None, end=None, kind="text"):
    return Passage(
        id=id, document="K", page="1", pdf_page=1, kind=kind, refs=[], heading="",
        text=text, effective_from=start, effective_until=end,
    )  # fmt: skip


@pytest.fixture
def pool():
    try:
        store.prepare()
    except psycopg.OperationalError:
        pytest.skip("needs Postgres")
    with psycopg.connect(store.address(), autocommit=True) as connection:
        connection.execute("DROP SCHEMA IF EXISTS test CASCADE; CREATE SCHEMA test")
        connection.execute("CREATE TABLE test.passages (LIKE public.passages INCLUDING ALL)")
        connection.execute("CREATE TABLE test.words (LIKE public.words INCLUDING ALL)")
        made = store.connect(options="-c search_path=test,public")
        yield made
        made.close()
        connection.execute("DROP SCHEMA test CASCADE")


@pytest.fixture
def search(pool):
    made = [
        passage("guard", "Guarding should be 1100mm high"),
        passage("drain", "The drain should fall at 1:40"),
        passage("old", "One alarm on each storey", end="2029-09-01"),
        passage("new", "One alarm in each room", start="2029-09-02"),
        passage("t-1", f"{TOP}\nWall | 0.18", kind="table"),
        passage("t-2", f"{TOP}\nDoor | 1.4", kind="table"),
        passage("t-3", "Table 5\nPart | Height\nStep | 220mm\nGate | 900mm", kind="table"),
    ]
    store.load(pool, made, Vectors())
    return store.Search(pool, Vectors(), LastFirst(), at_once=1, patience=0.05)


TOP = "Table 4\nPart | Limit\nRoof | 0.15"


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


class Broken:
    def scores(self, question, texts):
        raise RuntimeError("no memory left")


def test_a_broken_reranker_leaves_the_simpler_order(search):
    assert search("drain").full
    search.reranker = Broken()
    hits = search("drain")
    assert ids(hits) == ids(search("drain", mode="both")) and not hits.full
    search.reranker = LastFirst()
    assert search("drain").full  # the failure gave its turn back


def test_a_busy_reranker_is_left_out_instead_of_waited_for(search):
    search.turns.acquire()
    assert not search("drain").full
    search.turns.release()
    assert search("drain").full


def test_searches_can_run_at_the_same_time(search):
    with ThreadPoolExecutor(8) as many:
        found = list(many.map(lambda _: ids(search("railing", mode="both")), range(40)))
    assert all(hits == found[0] for hits in found)


def test_a_search_changes_nothing_so_the_database_can_be_read_only(search):
    fixed = "-c search_path=test,public -c default_transaction_read_only=on"
    pool = store.connect(options=fixed)
    assert store.Search(pool, Vectors(), LastFirst()).ready()
    assert ids(store.Search(pool, Vectors(), LastFirst())("drain")) == ids(search("drain"))
    pool.close()


def test_an_empty_or_missing_database_is_not_ready(pool):
    search = store.Search(pool, Vectors(), LastFirst())
    assert not search.ready()
    pool.close()
    assert not search.ready()


def test_a_table_cut_in_two_is_put_back_together(search):
    parts = {hit.id: hit for hit in search._hits({"t-1": 0, "t-2": 0, "t-3": 0, "guard": 0})}
    assert search.whole(parts["t-2"]).text == f"{TOP}\nWall | 0.18\nDoor | 1.4"
    assert search.whole(parts["t-1"]) == search.whole(parts["t-2"])
    assert search.whole(parts["t-3"]) == parts["t-3"]
    assert search.whole(parts["guard"]) == parts["guard"]


def test_fusion_prefers_what_both_searches_found():
    assert list(store.fuse([["a", "b"], ["c", "b"]])) == ["b", "a", "c"]
