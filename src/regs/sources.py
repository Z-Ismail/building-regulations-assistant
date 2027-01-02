"""The list of source documents, and how to download them."""

import hashlib
import tomllib
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path

import httpx


@dataclass(frozen=True)
class Document:
    code: str
    title: str
    edition: str
    columns: int
    pages: int
    url: str
    sha256: str

    @property
    def name(self) -> str:
        return f"Approved Document {self.code}: {self.title}"

    def path(self, folder: Path) -> Path:
        return folder / f"{self.code}.pdf"


def documents() -> list[Document]:
    text = files("regs").joinpath("sources.toml").read_text(encoding="utf-8")
    return [Document(**entry) for entry in tomllib.loads(text)["document"]]


def fetch(folder: Path) -> None:
    """Download every document, refusing any file that isn't the pinned version."""
    folder.mkdir(parents=True, exist_ok=True)
    for doc in documents():
        path = doc.path(folder)
        if path.exists() and _hash(path.read_bytes()) == doc.sha256:
            continue
        body = httpx.get(doc.url, timeout=120, follow_redirects=True).raise_for_status().content
        if _hash(body) != doc.sha256:
            raise ValueError(f"{doc.name} has changed at its source. Check the new edition first.")
        path.write_bytes(body)


def _hash(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()
