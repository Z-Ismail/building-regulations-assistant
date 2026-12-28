"""Keeps passages in Postgres and finds them again, by words, by meaning, or by both."""

import datetime as dt
import os
from dataclasses import dataclass, fields, replace
from importlib.resources import files

import numpy as np
import psycopg
from pgvector.psycopg import register_vector
from psycopg.rows import class_row

from regs.models import Embedder, Reranker
from regs.passages import REPEATED, Passage
from regs.sources import documents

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


def connect(url: str | None = None) -> psycopg.Connection:
    url = url or os.environ.get("DATABASE_URL", "postgresql://regs:regs@localhost/regs")
    connection = psycopg.connect(url, autocommit=True)
    connection.execute(files("regs").joinpath("schema.sql").read_text())
    register_vector(connection)
    return connection


def described(passage: Passage, names: dict[str, str]) -> str:
    """A passage on its own can be vague, so it is read together with where it came from."""
    return f"{names[passage.document]}. {passage.heading}\n{passage.text}"


def load(connection: psycopg.Connection, passages: list[Passage], embedder: Embedder) -> None:
    names = {d.code: d.title for d in documents()}
    vectors = embedder.passages([described(p, names) for p in passages])
    slots = ", ".join(["%s"] * (len(COLUMNS) + 1))
    with connection.transaction(), connection.cursor() as cursor:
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
    def __init__(self, connection, embedder: Embedder | None = None, reranker=None):
        self.connection = connection
        self.embedder = embedder or Embedder()
        self.reranker = reranker or Reranker()
        self.names = {d.code: d.title for d in documents()}

    def __call__(self, question: str, mode="reranked", limit=8, day: dt.date | None = None):
        if mode not in MODES:
            raise ValueError(f"mode must be one of {', '.join(MODES)}")
        given = {"day": day or dt.date.today(), "limit": CANDIDATES}
        rankings = []
        if mode != "meaning":
            rankings.append(self._ids(BY_WORDS, given | {"words": self._any_word(question)}))
        if mode != "words":
            vector = np.asarray(self.embedder.question(question), dtype=np.float32)
            rankings.append(self._ids(BY_MEANING, given | {"vector": vector}))
        scores = fuse(rankings)
        if mode != "reranked":
            return self._hits(dict(list(scores.items())[:limit]))
        hits = self._hits(dict(list(scores.items())[:CANDIDATES]))
        marks = self.reranker.scores(question, [described(h, self.names) for h in hits])
        for hit, mark in zip(hits, marks, strict=True):
            hit.score = float(mark)
        return sorted(hits, key=lambda h: -h.score)[:limit]

    def whole(self, hit: Hit) -> Hit:
        """A long table is cut into several passages. Put it back together, so no row is missing."""
        if hit.kind != "table":
            return hit
        query = """SELECT id, text FROM passages
                   WHERE document = %s AND pdf_page = %s AND kind = 'table'
                   ORDER BY length(id), id"""
        top = hit.text.split("\n")[:REPEATED]
        found = self.connection.execute(query, [hit.document, hit.pdf_page])
        parts = [(id, text.split("\n")) for id, text in found]
        parts = [(id, lines) for id, lines in parts if lines[:REPEATED] == top]
        rows = [line for _, lines in parts for line in lines[REPEATED:]]
        return replace(hit, id=parts[0][0], text="\n".join(top + rows))

    def _any_word(self, question: str) -> list[str]:
        """People don't use the guide's exact words, so match any of theirs instead of all."""
        query = "SELECT tsvector_to_array(to_tsvector('english', %s))"
        return self.connection.execute(query, [question]).fetchone()[0]

    def _ids(self, query: str, given: dict) -> list[str]:
        return [row[0] for row in self.connection.execute(query, given)]

    def _hits(self, scores: dict[str, float]) -> list[Hit]:
        columns = ", ".join(c if "effective" not in c else f"{c}::text" for c in COLUMNS)
        with self.connection.cursor(row_factory=class_row(Hit)) as cursor:
            cursor.execute(f"SELECT {columns} FROM passages WHERE id = ANY(%s)", [list(scores)])
            hits = {hit.id: hit for hit in cursor}
        for key, score in scores.items():
            hits[key].score = score
        return [hits[key] for key in scores]


def fuse(rankings: list[list[str]]) -> dict[str, float]:
    """Reciprocal rank fusion: add up 1 / (60 + place) over the lists a passage appears in."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for place, key in enumerate(ranking, 1):
            scores[key] = scores.get(key, 0) + 1 / (FUSION + place)
    return dict(sorted(scores.items(), key=lambda item: (-item[1], item[0])))
