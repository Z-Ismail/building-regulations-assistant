"""Keeps passages in Postgres and finds them again, by words, by meaning, or by both."""

import atexit
import datetime as dt
import logging
import os
from dataclasses import dataclass, fields, replace
from importlib.resources import files
from threading import BoundedSemaphore

import numpy as np
import psycopg
from pgvector.psycopg import register_vector
from psycopg.rows import class_row
from psycopg_pool import ConnectionPool

from regs.models import Embedder, Reranker
from regs.passages import REPEATED, Passage
from regs.sources import documents
from regs.watch import count, step

log = logging.getLogger(__name__)

CANDIDATES = 30  # how many passages each search passes on
FUSION = 60  # the usual constant for reciprocal rank fusion
COLUMNS = [f.name for f in fields(Passage)]
MODES = ("words", "meaning", "both", "reranked")

# A passage counts only if it is in force on the day being asked about.
IN_FORCE = """(effective_from IS NULL OR effective_from <= %(day)s)
          AND (effective_until IS NULL OR effective_until >= %(day)s)"""

# BM25 with its usual settings (1.2 and 0.75): rare words count for more, long passages for less.
BY_WORDS = f"""
    WITH size AS (
        SELECT count(*) AS passages, avg(length) AS average
        FROM (SELECT DISTINCT passage, length FROM words) AS each
    ), asked AS (
        SELECT word, count(*) AS holding FROM words WHERE word = ANY(%(words)s) GROUP BY word
    )
    SELECT id
    FROM asked JOIN words USING (word) JOIN passages ON id = passage, size
    WHERE {IN_FORCE}
    GROUP BY id
    ORDER BY sum(
        ln(1 + (size.passages - holding + 0.5) / (holding + 0.5))
        * times * 2.2 / (times + 1.2 * (0.25 + 0.75 * length / size.average))
    ) DESC, id
    LIMIT %(limit)s"""

COUNT_WORDS = """
    INSERT INTO words
    SELECT lexeme, id, cardinality(positions), sum(cardinality(positions)) OVER (PARTITION BY id)
    FROM passages, unnest(to_tsvector('english', %s || ' ' || heading || ' ' || text))
    WHERE document = %s"""

BY_MEANING = f"""
    SELECT id FROM passages WHERE {IN_FORCE}
    ORDER BY embedding <=> %(vector)s, id LIMIT %(limit)s"""


@dataclass
class Hit(Passage):
    score: float = 0.0


class Hits(list):
    """The passages found, best first. `full` is False if the re-ranker had to be left out.

    `close` holds the pages of every passage that was considered, as (guide, place in its PDF).
    """

    full = True
    close: frozenset[tuple[str, int]] = frozenset()


def address() -> str:
    return os.environ.get("DATABASE_URL", "postgresql://regs:regs@localhost/regs")


def prepare() -> None:
    """Create the tables. Only loading does this, so a search needs no right to change anything."""
    with psycopg.connect(address(), autocommit=True) as connection:
        connection.execute(files("regs").joinpath("schema.sql").read_text())


def connect(size: int = 4, wait: float = 30, **options) -> ConnectionPool:
    """Several connections, so that one visitor's search doesn't hold up another's."""
    pool = ConnectionPool(
        address(),
        min_size=1,
        max_size=size,
        kwargs={"autocommit": True, **options},
        configure=register_vector,
        check=ConnectionPool.check_connection,  # replaces one that the database has dropped
        open=False,
    )
    try:
        pool.open(wait=True, timeout=wait)
    except psycopg.OperationalError:
        pool.close()
        raise
    atexit.register(pool.close)
    return pool


def described(passage: Passage, names: dict[str, str]) -> str:
    """A passage on its own can be vague, so it is read together with where it came from."""
    return f"{names[passage.document]}. {passage.heading}\n{passage.text}"


def load(pool: ConnectionPool, passages: list[Passage], embedder: Embedder) -> None:
    names = {d.code: d.title for d in documents()}
    vectors = embedder.passages([described(p, names) for p in passages])
    slots = ", ".join(["%s"] * (len(COLUMNS) + 1))
    with (
        pool.connection() as connection,
        connection.transaction(),
        connection.cursor() as cursor,
    ):
        cursor.execute("TRUNCATE passages, words")
        cursor.executemany(
            f"INSERT INTO passages ({', '.join(COLUMNS)}, embedding) VALUES ({slots})",
            [
                [getattr(p, c) for c in COLUMNS] + [v]
                for p, v in zip(passages, vectors, strict=True)
            ],
        )
        cursor.executemany(COUNT_WORDS, [(names[d], d) for d in {p.document for p in passages}])


class Search:
    def __init__(
        self,
        pool: ConnectionPool,
        embedder: Embedder | None = None,
        reranker=None,
        at_once: int = 1,  # re-rankings that may run together; each keeps a processor busy
        patience: float = 2.0,  # seconds to wait for a turn before doing without
    ):
        self.pool = pool
        self.embedder = embedder or Embedder()
        self.reranker = reranker or Reranker()
        self.turns, self.patience = BoundedSemaphore(at_once), patience
        self.names = {d.code: d.title for d in documents()}

    def __call__(self, question: str, mode="reranked", limit=8, day: dt.date | None = None) -> Hits:
        if mode not in MODES:
            raise ValueError(f"mode must be one of {', '.join(MODES)}")
        given = {"day": day or dt.date.today(), "limit": CANDIDATES}
        rankings = []
        if mode != "meaning":
            with step("search.words"):
                rankings.append(self._ids(BY_WORDS, given | {"words": self._any_word(question)}))
        if mode != "words":
            with step("search.meaning"):
                vector = np.asarray(self.embedder.question(question), dtype=np.float32)
                rankings.append(self._ids(BY_MEANING, given | {"vector": vector}))
        scores = fuse(rankings)
        if mode != "reranked":
            return self._hits(dict(list(scores.items())[:limit]))
        hits = self._hits(dict(list(scores.items())[:CANDIDATES]))
        marks = self._marks(question, hits)
        if marks is not None:
            for hit, mark in zip(hits, marks, strict=True):
                hit.score = float(mark)
        found = Hits(sorted(hits, key=lambda h: -h.score)[:limit])
        found.full = marks is not None
        found.close = frozenset((h.document, h.pdf_page) for h in hits)
        return found

    def ready(self) -> bool:
        try:
            with self.pool.connection(timeout=2) as connection:
                return connection.execute("SELECT EXISTS (SELECT FROM passages)").fetchone()[0]
        except psycopg.Error:
            return False

    def _marks(self, question: str, hits: Hits) -> np.ndarray | None:
        """The re-ranker's scores, or None if it is broken or too busy.

        The order without it is nearly as good, and much better than an error or a long queue.
        """
        if not self.turns.acquire(timeout=self.patience):
            count("search.simpler", reason="busy")
            return None
        try:
            with step("search.rerank"):
                return self.reranker.scores(question, [described(h, self.names) for h in hits])
        except Exception:  # whatever went wrong, the visitor still gets an answer
            log.exception("the re-ranker failed, so the simpler search was used")
            count("search.simpler", reason="failed")
            return None
        finally:
            self.turns.release()

    def whole(self, hit: Hit) -> Hit:
        """A long table is cut into several passages. Put it back together, so no row is missing."""
        if hit.kind != "table":
            return hit
        query = """SELECT id, text FROM passages
                   WHERE document = %s AND pdf_page = %s AND kind = 'table'
                   ORDER BY length(id), id"""
        top = hit.text.split("\n")[:REPEATED]
        with self.pool.connection() as connection:
            found = connection.execute(query, [hit.document, hit.pdf_page]).fetchall()
        parts = [(id, text.split("\n")) for id, text in found]
        parts = [(id, lines) for id, lines in parts if lines[:REPEATED] == top]
        rows = [line for _, lines in parts for line in lines[REPEATED:]]
        return replace(hit, id=parts[0][0], text="\n".join(top + rows))

    def _any_word(self, question: str) -> list[str]:
        """People don't use the guide's exact words, so match any of theirs instead of all."""
        query = "SELECT tsvector_to_array(to_tsvector('english', %s))"
        with self.pool.connection() as connection:
            return connection.execute(query, [question]).fetchone()[0]

    def _ids(self, query: str, given: dict) -> list[str]:
        with self.pool.connection() as connection:
            return [row[0] for row in connection.execute(query, given)]

    def _hits(self, scores: dict[str, float]) -> Hits:
        columns = ", ".join(c if "effective" not in c else f"{c}::text" for c in COLUMNS)
        query = f"SELECT {columns} FROM passages WHERE id = ANY(%s)"
        with (
            self.pool.connection() as connection,
            connection.cursor(row_factory=class_row(Hit)) as cursor,
        ):
            hits = {hit.id: hit for hit in cursor.execute(query, [list(scores)])}
        for key, score in scores.items():
            hits[key].score = score
        return Hits(hits[key] for key in scores)


def fuse(rankings: list[list[str]]) -> dict[str, float]:
    """Reciprocal rank fusion: add up 1 / (60 + place) over the lists a passage appears in."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for place, key in enumerate(ranking, 1):
            scores[key] = scores.get(key, 0) + 1 / (FUSION + place)
    return dict(sorted(scores.items(), key=lambda item: (-item[1], item[0])))
