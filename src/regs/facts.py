"""Compares figures and wording the way a careful reader would: 1.1 m and 1,100mm are the same."""

import re

UNIT = {"m": 1000, "metres": 1000, "metre": 1000, "cm": 10, "mm": 1, "millimetres": 1}
LENGTH = re.compile(r"(\d+(?:\.\d+)?)\s*(millimetres|metres|metre|mm|cm|m)\b(?!\s*/)")
NUMBER = re.compile(r"\d+(?:\.\d+)?")
SAME = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-", "−": "-"})


def plain(text: str) -> str:
    """Lower case, single spaces, no commas inside numbers, and every length in millimetres."""
    text = re.sub(r"\s+", " ", text.translate(SAME)).strip().lower()
    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", text)
    return LENGTH.sub(lambda m: f"{float(m[1]) * UNIT[m[2]]:g}mm", text)


def numbers(text: str) -> set[str]:
    return {f"{float(n):g}" for n in NUMBER.findall(plain(text))}


def contains(text: str, wanted: str) -> bool:
    """True if any of the wordings, separated by bars, is there.

    Part of a longer word or number doesn't count, but a figure may have its unit attached.
    """
    return any(_has(plain(text), plain(wording)) for wording in wanted.split("|"))


def _has(text: str, wording: str) -> bool:
    pattern = re.escape(wording).replace(r"\ ", r"\s*")
    ending = r"(?!\d|\.\d)" if wording[-1].isdigit() else r"(?!\w)"
    return re.search(rf"(?<![\w.]){pattern}{ending}", text) is not None


def quoted(text: str, quote: str) -> bool:
    """True if the quote is in the text, ignoring how it is spaced and punctuated.

    A quote may leave words out if it marks the gap with three dots.
    """
    bare = _bare(text)
    parts = [p for p in map(_bare, re.split(r"\.{3}|…", quote)) if p]
    start = 0
    for part in parts:
        start = bare.find(part, start)
        if start < 0:
            return False
        start += len(part)
    return bool(parts)


def _bare(text: str) -> str:
    return re.sub(r"[^\w.%/]+", "", plain(text)).strip(".")
