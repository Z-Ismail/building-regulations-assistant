"""The test questions, and how a search result is marked against them."""

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

PATH = Path("evals/questions.toml")


@dataclass(frozen=True)
class Question:
    id: str
    kind: str
    question: str
    locked: bool
    answer: str = ""
    evidence: list[list[str]] = field(default_factory=list)
    keys: list[str] = field(default_factory=list)
    source: str = ""
    note: str = ""


def read(path: Path = PATH, locked: bool = False) -> list[Question]:
    """The open questions, or the locked ones when asked for by name. Never both at once."""
    everything = tomllib.loads(path.read_text(encoding="utf-8"))["question"]
    return [Question(**q) for q in everything if q["locked"] == locked]


def places(question: Question, found: list[str]) -> list[int | None]:
    """For each fact the answer needs, the place (from 1) of the first page that holds it."""
    return [
        next((place for place, page in enumerate(found, 1) if page in pages), None)
        for pages in question.evidence
    ]


def marks(question: Question, found: list[str], limit: int = 8) -> dict[str, float]:
    """`found` lists the page of each passage, best first."""
    where = places(question, found[:limit])
    last = None if None in where else max(where)
    return {
        "found": float(last is not None),  # every page it needs is there
        "first": float(last is not None and last <= len(where)),  # and at the very top
        "rank": 1 / last if last else 0.0,
    }
