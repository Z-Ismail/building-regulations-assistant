"""Turns each PDF page into lines of text in reading order.

Older guides are set in two columns, so a line is split at the gutter unless something on the page
(a wide table or diagram) really does cross it. Inside a table, cells stay on one line separated by
" | " so a value keeps its row heading.
"""

import re
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path

import pdfplumber

HEADER_BOTTOM = 48
FOOTER_TOP = 796
CELL_GAP = 9
TABLE_TEXT = 10.4
DEFINITIONS = re.compile(r"key terms|glossary|definitions", re.I)
UNTIL = re.compile(r"^Effective until (\d+ \w+ \d{4})", re.I)
FROM = re.compile(r"^\d{4} amendment\s*. effective from (\d+ \w+ \d{4})", re.I)


# Characters that some guides store under private codes, checked by eye against the page.
GLYPHS = str.maketrans(
    {"\ue023": "≤", "\ue024": "≥", "\ufffd": "×", "´": "×", "˜": "ff", "ƒ": "ffi", "\x03": "ffi"}
)


@dataclass
class Line:
    text: str
    size: float
    bold: bool
    x: float
    top: float
    column: int = 0


@dataclass
class Page:
    number: int  # position in the PDF file
    label: str  # number printed on the page
    section: str
    lines: list[Line] = field(default_factory=list)
    effective_from: str | None = None
    effective_until: str | None = None


def read_pages(path: Path, columns: int) -> list[Page]:
    with pdfplumber.open(path) as pdf:
        pages = []
        definitions = False  # newer guides are one column wide except for these pages
        for number, raw in enumerate(pdf.pages, 1):
            page = _read_page(raw, number, columns)
            if page.lines and page.lines[0].size >= 20:
                definitions = bool(DEFINITIONS.search(page.lines[0].text))
            if definitions and columns == 1:
                page = _read_page(raw, number, 2)
            pages.append(page)
            raw.close()
    _fill_labels(pages)
    return pages


def _read_page(raw, number: int, columns: int) -> Page:
    clean = raw.dedupe_chars(tolerance=1.5).filter(lambda o: not _watermark(o))
    words = clean.extract_words(
        extra_attrs=["fontname", "size"],
        x_tolerance_ratio=0.18,
        y_tolerance=2,
        line_dir_rotated="ltr",
        char_dir_rotated="btt",  # sideways labels read bottom to top
    )
    header = [w for w in words if w["bottom"] <= HEADER_BOTTOM and 12 <= w["size"] <= 15]
    footer = [w for w in words if w["top"] >= FOOTER_TOP]
    body = [w for w in words if w["bottom"] > HEADER_BOTTOM and w["top"] < FOOTER_TOP]
    body = [w for w in body if w["size"] < 40]
    page = Page(number, _label(footer), " ".join(w["text"] for w in header).strip())
    gutter = _gutter(body, raw.width) if columns == 2 else None
    page.lines = _in_reading_order(_lines(body), gutter, _wide_boxes(raw, gutter))
    kept = []
    for line in page.lines:
        if match := UNTIL.match(line.text):
            page.effective_until = match[1]
        elif match := FROM.match(line.text):
            page.effective_from = match[1]
        else:
            kept.append(line)
    page.lines = kept
    return page


def _watermark(obj) -> bool:
    """ "ONLINE VERSION" is printed at the top and bottom of every page in 20pt bold."""
    if obj.get("object_type") != "char":
        return False
    edge = obj["top"] < 40 or obj["top"] > 800
    return edge and 19 <= obj["size"] <= 21 and "Bold" in obj["fontname"]


def _label(footer: list[dict]) -> str:
    for word in footer:
        if re.fullmatch(r"\d{1,3}|[ivx]{1,5}", word["text"]):
            return word["text"]
    return ""


def _fill_labels(pages: list[Page]) -> None:
    """Work out missing or misread page numbers from the offset most pages agree on."""
    offsets = [p.number - int(p.label) for p in pages if p.label.isdigit()]
    if not offsets:
        for page in pages:
            page.label = str(page.number)
        return
    offset = max(set(offsets), key=offsets.count)
    for page in pages:
        expected = page.number - offset
        if expected >= 1:
            page.label = str(expected)


def _gutter(words: list[dict], width: float) -> float | None:
    """Find the vertical strip near the middle of the page that the fewest words cross."""
    if not words:
        return None
    middle = width / 2
    candidates = [middle + step for step in range(-45, 46, 3)]
    crossings = {x: sum(w["x0"] < x + 4 and w["x1"] > x - 4 for w in words) for x in candidates}
    best = min(crossings.values())
    clear = [x for x in candidates if crossings[x] == best]
    return clear[len(clear) // 2]


def _wide_boxes(raw, gutter: float | None) -> list[tuple[float, float]]:
    """Vertical ranges covered by a framed table or diagram that spans both columns."""
    if gutter is None:
        return []
    shapes = [*raw.rects, *raw.lines]
    rules = sorted(
        {
            round(edge, 1)
            for s in shapes
            if s["x0"] < gutter - 80 and s["x1"] > gutter + 80
            for edge in (s["top"], s["bottom"])
            if HEADER_BOTTOM < edge < FOOTER_TOP - 3
        }
    )
    ranges = []
    for upper, lower in pairwise(rules):
        inside_box = any(
            s["x0"] < gutter - 80
            and s["x1"] > gutter + 80
            and s["top"] <= upper + 1
            and s["bottom"] >= lower - 1
            for s in raw.rects
        )
        if inside_box or lower - upper < 160:
            ranges.append((upper - 1, lower + 1))
    return ranges


def _lines(words: list[dict]) -> list[list[dict]]:
    """Group words that sit on the same baseline, gluing superscripts to the word they follow."""
    rows: list[list[dict]] = []
    words = _attach_superscripts(words)
    for word in sorted(words, key=lambda w: (w["bottom"], w["x0"])):
        for row in reversed(rows[-6:]):
            if abs(row[0]["bottom"] - word["bottom"]) <= 2.2:
                row.append(word)
                break
        else:
            rows.append([word])
    return [sorted(row, key=lambda w: w["x0"]) for row in rows]


def _attach_superscripts(words: list[dict]) -> list[dict]:
    """ "kWh/m" followed by a small raised "2" becomes "kWh/m2"."""
    small = [w for w in words if w["size"] < 8 and len(w["text"]) <= 6]
    kept = [dict(w) for w in words if not (w["size"] < 8 and len(w["text"]) <= 6)]
    for mark in small:
        for word in kept:
            if (
                -1.5 <= mark["x0"] - word["x1"] <= 2.5
                and mark["size"] <= word["size"] * 0.75
                and mark["top"] < word["bottom"] + 3
                and mark["bottom"] > word["top"] - 3
            ):
                word["text"] += mark["text"]
                word["x1"] = mark["x1"]
                break
        else:
            kept.append(mark)
    return kept


def _in_reading_order(rows, gutter, wide) -> list[Line]:
    if gutter is None:
        return [_line(row) for row in rows]
    ordered: list[Line] = []
    left: list[Line] = []
    right: list[Line] = []

    def flush():
        ordered.extend(left)
        ordered.extend(right)
        left.clear()
        right.clear()

    in_wide_table = False
    for row in rows:
        top = min(w["top"] for w in row)
        crosses = _crosses(row, gutter)
        boxed = any(a <= top <= b for a, b in wide)
        if crosses and re.match(r"Table|Diagram", row[0]["text"]) and row[0]["size"] >= 11:
            in_wide_table = True  # stays wide until ordinary text starts again
        elif in_wide_table and any(w["size"] > TABLE_TEXT and not _heavy(w) for w in row):
            in_wide_table = False
        if crosses or boxed or in_wide_table:
            flush()
            ordered.append(_line(row))
            continue
        if one := [w for w in row if w["x1"] <= gutter + 2]:
            left.append(_line(one, 1))
        if two := [w for w in row if w["x1"] > gutter + 2]:
            right.append(_line(two, 2))
    flush()
    return ordered


def _crosses(row: list[dict], gutter: float) -> bool:
    """True when the text runs across the gutter instead of stopping short of it."""
    if any(w["x0"] < gutter - 2 and w["x1"] > gutter + 2 for w in row):
        return True
    left = [w["x1"] for w in row if w["x1"] <= gutter + 2]
    right = [w["x0"] for w in row if w["x1"] > gutter + 2]
    return bool(left and right) and min(right) - max(left) < CELL_GAP


def _heavy(word: dict) -> bool:
    return bool(re.search(r"Bold|Semibold|Bd", word["fontname"]))


def _line(row: list[dict], column: int = 0) -> Line:
    parts = [row[0]["text"]]
    for before, after in pairwise(row):
        gap = after["x0"] - before["x1"]
        parts.append(
            " | " if gap > CELL_GAP and max(before["size"], after["size"]) < TABLE_TEXT else " "
        )
        parts.append(after["text"])
    letters = sum(len(w["text"]) for w in row)
    size = max(row, key=lambda w: len(w["text"]))["size"]
    heavy = sum(len(w["text"]) for w in row if _heavy(w))
    return Line(
        text="".join(parts).translate(GLYPHS),
        size=round(size, 1),
        bold=heavy > letters * 0.6,
        x=row[0]["x0"],
        top=min(w["top"] for w in row),
        column=column,
    )
