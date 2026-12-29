"""Cuts pages into passages: the unit that gets searched, shown to the model and cited.

A passage never runs over a page, so every citation points at one page a reader can open. Tables
and diagrams stay whole. Short neighbouring paragraphs under the same heading are joined.
"""

import re
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime

from regs.extract import Line, Page
from regs.sources import Document

TARGET_WORDS = 180
MAX_WORDS = 320
REPEATED = 3  # lines of a long table, its caption and headings, that every part of it starts with
PARAGRAPH = re.compile(r"^(\d{1,2}\.\d{1,3}[a-zA-Z]?|\d[A-Z]\d{1,2}|[A-Z]\d{0,2}\.?\d{1,2})\s+\S")
CAPTION = re.compile(
    r"^(Table|Diagram|Figure)\s+"
    r"(to Diagram \d+[a-z]?|[A-Z]?\d+(?:\.\d+)?[a-z]?):?"
    r"(?:$|\s+(?=[A-Z(–-]))"
)
SKIPPED = re.compile(
    r"^(contents|index|main changes|approved documents$|the approved documents)", re.I
)
# Leftovers from inside diagrams: stray footnote marks and single letters of rotated labels.
STRAY = re.compile(r"^(\(\d+\)\s*)+$|^[a-z]{1,2}$|^h1 h2$")
PART = re.compile(r"^Section \d+:")
PART_ENDS = re.compile(r"^(Section \d+:|(Appendix|Requirements?|Optional requirement)\b)", re.I)
SUBHEAD = "\x00"


@dataclass
class Passage:
    id: str
    document: str
    page: str
    pdf_page: int
    kind: str  # "text" or "table"
    refs: list[str]  # paragraph, table and diagram numbers in the passage
    heading: str
    text: str
    effective_from: str | None = None
    effective_until: str | None = None

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass
class _Unit:
    kind: str
    ref: str | None
    heading: str
    lines: list[str]
    part: str = ""  # the numbered section of the guide, such as "Section 3: Category 3 ..."

    @property
    def words(self) -> int:
        return sum(len(line.split()) for line in self.lines)


def build(doc: Document, pages: list[Page], repair=lambda text: text) -> list[Passage]:
    body = _body_size(pages)
    heading, part, last_ref, skipping = "", "", None, False
    passages: list[Passage] = []
    for page in pages:
        lines = [x for x in page.lines if not STRAY.match(x.text)]
        if not lines:
            continue
        first = next((x for x in lines if x.size >= body + 2), None)
        if first is not None and first.size >= 20 and first.text.lower() == "index":
            break  # nothing worth searching comes after the index
        if first is not None and first is lines[0]:
            skipping = bool(SKIPPED.match(first.text))
        if skipping or SKIPPED.match(page.section) or _is_contents(lines):
            continue
        units, heading, part, last_ref = _units(lines, body, heading, part, last_ref)
        for index, unit in enumerate(_join(units), 1):
            passages.append(_passage(doc, page, index, unit, repair))
    return [p for p in passages if len(p.text.split()) >= 8]


def drop_repeats(passages: list[Passage]) -> list[Passage]:
    """The front matter is the same in every guide, so keep the first copy only."""
    seen, kept = set(), []
    for passage in passages:
        front = not passage.page.isdigit()
        if front and passage.text in seen:
            continue
        seen.add(passage.text)
        kept.append(passage)
    return kept


def _body_size(pages: list[Page]) -> float:
    sizes = Counter()
    for page in pages:
        for line in page.lines:
            sizes[line.size] += len(line.text)
    return sizes.most_common(1)[0][0]


def _is_contents(lines: list[Line]) -> bool:
    ends_in_page = sum(bool(re.search(r"\s\d{1,3}$", x.text)) for x in lines)
    dotted = sum("....." in x.text or ". . ." in x.text for x in lines)
    return (
        len(lines) > 10
        and (dotted > 4 or ends_in_page > len(lines) * 0.6)
        and not any(CAPTION.match(x.text) and i < 3 for i, x in enumerate(lines))
    )


def _units(lines, body, heading, part, last_ref):
    units: list[_Unit] = []
    current = _Unit("text", f"{last_ref} continued" if last_ref else None, heading, [], part)
    heading_open = False
    part_size = 0.0  # set while the title of a section may still run onto another line
    caption_line: Line | None = None

    def start(kind, ref):
        nonlocal current
        if current.lines:
            units.append(current)
        current = _Unit(kind, ref, heading, [], part)

    for line in lines:
        caption = CAPTION.match(line.text) if line.size >= body - 0.1 else None
        if caption_line and not caption and line.bold and line.size == caption_line.size:
            current.lines.append(line.text)  # a caption that runs onto a second line
            continue
        caption_line = None
        is_heading = line.bold and line.size >= body + 1.4 and not caption
        paragraph = PARAGRAPH.match(line.text) if line.size >= body - 0.6 else None
        if is_heading:
            # A heading printed over two lines counts as one.
            heading = f"{heading} {line.text}" if heading_open else line.text
            if PART_ENDS.match(line.text):
                part = line.text if PART.match(line.text) else "" if line.size > body + 3 else part
                part_size = line.size if PART.match(line.text) else 0.0
            elif part_size == line.size:
                part = f"{part} {line.text}"
            else:
                part_size = 0.0
            if not heading_open:
                start("text", None)
            current.heading, current.part = heading, part
            heading_open = True
            last_ref = None
            continue
        heading_open, part_size = False, 0.0
        if caption:
            ref = f"{caption[1]} {caption[2]}"
            if caption[1] == "Diagram" and _caption_below(current, line, body):
                current.kind = "table"
                current.ref = f"{current.ref}, {ref}" if current.ref else ref
                current.lines.append(line.text)
                start("text", None)
            else:
                start("table", ref)
                current.lines.append(line.text)
                caption_line = line
            continue
        if paragraph and not (current.kind == "table" and line.size < body - 0.6):
            last_ref = paragraph[1]
            if current.lines and all(x.startswith(SUBHEAD) for x in current.lines):
                current.ref = last_ref
            else:
                start("text", last_ref)
        elif line.bold and line.size >= body - 0.1 and _looks_like_subhead(line.text):
            start("text", None)
            current.lines.append(SUBHEAD + line.text)
            continue
        elif current.kind == "table" and line.size >= body - 0.1 and current.words > 12:
            if not line.bold:
                start("text", None)
        current.lines.append(line.text)
    if current.lines:
        units.append(current)
    return units, heading, part, last_ref


def _looks_like_subhead(text: str) -> bool:
    return len(text) < 70 and text[0].isupper() and not text.endswith((".", ",", ";"))


def _caption_below(current: _Unit, caption: Line, body: float) -> bool:
    """Newer guides print a diagram's caption underneath it, in the body size."""
    return bool(current.lines) and caption.size >= body - 0.1 and not caption.bold


def _join(units: list[_Unit]) -> list[_Unit]:
    joined: list[_Unit] = []
    for unit in units:
        previous = joined[-1] if joined else None
        if (
            previous
            and previous.kind == unit.kind == "text"
            and previous.heading == unit.heading
            and previous.words + unit.words <= TARGET_WORDS
        ):
            previous.lines += unit.lines
            previous.ref = ", ".join(r for r in (previous.ref, unit.ref) if r) or None
        else:
            joined.append(unit)
    return [part for unit in joined for part in _split(unit)]


def _split(unit: _Unit) -> list[_Unit]:
    """Cut an over-long unit between lines, repeating a table's caption and column headings."""
    if unit.words <= MAX_WORDS:
        return [unit]
    top = unit.lines[:REPEATED] if unit.kind == "table" else []
    parts, lines, words = [], [], 0
    for line in unit.lines:
        count = len(line.split())
        if words + count > MAX_WORDS - 40 and lines:
            parts.append(_Unit(unit.kind, unit.ref, unit.heading, lines, unit.part))
            lines, words = list(top), sum(len(x.split()) for x in top)
        lines.append(line)
        words += count
    parts.append(_Unit(unit.kind, unit.ref, unit.heading, lines, unit.part))
    return parts


def _passage(doc: Document, page: Page, index: int, unit: _Unit, repair) -> Passage:
    if unit.kind == "table":
        text = "\n".join(unit.lines).replace(SUBHEAD, "")
    else:
        text = _flow(unit.lines)
    running = page.section.capitalize()
    title = unit.part.partition(": ")[2]
    part = "" if unit.part in unit.heading or title.lower() == running.lower() else unit.part
    above = (running, part, unit.heading)
    heading = " > ".join(dict.fromkeys(x for x in above if x))
    return Passage(
        id=f"{doc.code}-p{page.label or f'pdf{page.number}'}-{index}",
        document=doc.code,
        page=page.label,
        pdf_page=page.number,
        kind=unit.kind,
        refs=[r.strip() for r in unit.ref.split(",")] if unit.ref else [],
        heading=repair(heading),
        text=repair(text),
        effective_from=_iso(page.effective_from),
        effective_until=_iso(page.effective_until),
    )


def _flow(lines: list[str]) -> str:
    """Rejoin wrapped lines, keeping a break before each numbered paragraph and list item."""
    out = ""
    after_subhead = False
    for line in lines:
        if after_subhead or line.startswith(SUBHEAD):
            out += "\n" + line.lstrip(SUBHEAD)
        elif PARAGRAPH.match(line) or re.match(r"^([a-z]{1,3}\.|•|NOTE)\s", line):
            out += "\n" + line
        elif out.endswith("-") and line[:1].islower():
            out += line
        else:
            out += (" " if out else "") + line
        after_subhead = line.startswith(SUBHEAD)
    return out.strip()


def _iso(date: str | None) -> str | None:
    return datetime.strptime(date, "%d %B %Y").date().isoformat() if date else None
