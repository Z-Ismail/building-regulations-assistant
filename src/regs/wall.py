"""Draws every page of every guide, small, into one picture, for the house on the web page."""

from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pypdfium2
from PIL import Image

from regs.sources import Document, documents

WIDE, HIGH = 72, 102  # of one page, in dots
ACROSS = 65  # pages in a row
SHARPER = 2.4  # drawn this much larger, then shrunk, so that the lines of text stay even


def draw(folder: Path, output: Path) -> int:
    """The pages in order, guide by guide. Returns how many there are."""
    docs = documents()
    total = sum(doc.pages for doc in docs)
    wall = Image.new("RGB", (WIDE * ACROSS, HIGH * -(-total // ACROSS)), "white")
    with ProcessPoolExecutor() as pool:
        drawn = pool.map(_pages, docs, [folder] * len(docs))
        for place, page in enumerate(page for pages in drawn for page in pages):
            small = Image.frombytes("RGB", (WIDE, HIGH), page)
            wall.paste(small, (place % ACROSS * WIDE, place // ACROSS * HIGH))
    wall.save(output, quality=72, method=4)
    return total


def _pages(doc: Document, folder: Path) -> list[bytes]:
    pdf = pypdfium2.PdfDocument(doc.path(folder))
    if len(pdf) != doc.pages:
        raise ValueError(f"{doc.name} has {len(pdf)} pages, not the {doc.pages} in sources.toml")
    made = []
    for page in pdf:
        large = page.render(scale=SHARPER * WIDE / page.get_width()).to_pil().convert("RGB")
        made.append(large.resize((WIDE, HIGH), Image.Resampling.LANCZOS).tobytes())
    return made
