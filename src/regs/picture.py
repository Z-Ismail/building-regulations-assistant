"""Draws a page of a guide with the quoted words marked, so a reader can check them in place."""

import io
import re
from itertools import groupby
from pathlib import Path

import pdfplumber

from regs.extract import GLYPHS

RESOLUTION = 150  # dots an inch: sharp enough to read, small enough to load quickly
MARKER = (255, 214, 10, 110)
Box = tuple[float, float, float, float]


def draw(path: Path, number: int, quote: str = "") -> bytes:
    """A PNG of one page. `number` is the page's position in the PDF, from 1."""
    with pdfplumber.open(path) as pdf:
        if not 1 <= number <= len(pdf.pages):
            raise IndexError(f"{path.name} has no page {number}")
        page = pdf.pages[number - 1]
        image = page.to_image(resolution=RESOLUTION, antialias=True)
        for box in boxes(page, quote):
            image.draw_rect(box, fill=MARKER, stroke=None)
        out = io.BytesIO()
        image.annotated.save(out, "PNG")
    return out.getvalue()


def places(path: Path, number: int, quote: str) -> list[Box]:
    """Where the quote is, as shares of the page, so that it fits a picture of any size."""
    with pdfplumber.open(path) as pdf:
        if not 1 <= number <= len(pdf.pages):
            raise IndexError(f"{path.name} has no page {number}")
        page = pdf.pages[number - 1]
        wide, high = float(page.width), float(page.height)
        return [
            (left / wide, top / high, right / wide, bottom / high)
            for left, top, right, bottom in boxes(page, quote)
        ]


def boxes(page, quote: str) -> list[Box]:
    """Where the quote is on the page, one box for each line of it. Empty if it can't be placed.

    Words are tried in several orders, because a page may have two columns, or a table whose
    sentences wrap inside a cell.
    """
    parts = [part for part in map(_letters, re.split(r"\.{3}|…", quote)) if part]
    cells = [cell for cell in map(_letters, re.split(r"\.{3}|…|\||\n", quote)) if cell]
    words = page.extract_words()
    middle = page.width / 2
    orders = [
        words,
        page.extract_words(use_text_flow=True),
        sorted(words, key=lambda w: w["x0"] >= middle),  # the left column, then the right
    ]
    for wanted in (parts, cells):
        for order in orders:
            if wanted and (found := _find(order, wanted)):
                return _lines(found)
    return []


def _find(words: list[dict], parts: list[str]) -> list[dict]:
    text, owner = "", []
    for index, word in enumerate(words):
        letters = _letters(word["text"])
        text += letters
        owner += [index] * len(letters)
    found, start = [], 0
    for part in parts:
        at = text.find(part, start)
        if at < 0:
            return []
        start = at + len(part)
        found += [words[i] for i in dict.fromkeys(owner[at:start])]
    return found


def _lines(words: list[dict]) -> list[Box]:
    runs = groupby(words, key=lambda w: round(w["bottom"] / 3))
    joined = []
    for _, run in runs:
        run = list(run)
        joined.append(
            (
                min(w["x0"] for w in run) - 1,
                min(w["top"] for w in run) - 1,
                max(w["x1"] for w in run) + 1,
                max(w["bottom"] for w in run) + 1,
            )
        )
    return joined


def _letters(text: str) -> str:
    return re.sub(r"[\W_]+", "", text.translate(GLYPHS).lower())
