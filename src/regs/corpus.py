"""Turns the PDFs into one file of passages."""

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from regs.extract import Page, read_pages
from regs.passages import Passage, build, drop_repeats
from regs.repair import Repairer
from regs.sources import Document, documents


def make(pdf_folder: Path, output: Path) -> list[Passage]:
    docs = documents()
    with ProcessPoolExecutor() as pool:
        pages = list(pool.map(_read, docs, [pdf_folder] * len(docs)))
    repair = Repairer(line.text for doc in pages for page in doc for line in page.lines)
    passages = drop_repeats(
        [
            passage
            for doc, its_pages in zip(docs, pages, strict=True)
            for passage in build(doc, its_pages, repair)
        ]
    )
    with output.open("w", encoding="utf-8") as file:
        for passage in passages:
            file.write(json.dumps(passage.as_dict(), ensure_ascii=False) + "\n")
    return passages


def read(path: Path) -> list[Passage]:
    with path.open(encoding="utf-8") as file:
        return [Passage(**json.loads(line)) for line in file]


def _read(doc: Document, folder: Path) -> list[Page]:
    return read_pages(doc.path(folder), doc.columns)
