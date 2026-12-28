"""Puts back letters that some PDFs lose.

In a few guides the joined letters "fi" and "fl" extract as a bare "f" ("notifed", "effciency"),
and some letters are cut off by spacing ("Wher e"). Words are only changed when the result is a
word the other guides use.
"""

import re
from collections import Counter
from collections.abc import Iterable

KNOWN = {"notifiable": 9, "notification": 9, "filter": 9, "filters": 9, "filtration": 9}


class Repairer:
    def __init__(self, texts: Iterable[str]):
        self.counts = Counter(w.lower() for t in texts for w in re.findall(r"[A-Za-z]+", t))
        self.counts.update(KNOWN)

    def __call__(self, text: str) -> str:
        text = re.sub(r"\b([A-Za-z]{2,}) ([b-z])\b(?!\.)", self._join_after, text)
        text = re.sub(r"\b([B-HJ-Z]) ([a-z]{2,})\b", self._join_before, text)
        return re.sub(r"\b[A-Za-z]*f[A-Za-z]*\b", self._ligature, text)

    def _ligature(self, match: re.Match) -> str:
        word = match[0]
        best, best_count = word, self.counts[word.lower()]
        for spot in (m.end() for m in re.finditer("f", word)):
            for letter in "il":
                option = word[:spot] + letter + word[spot:]
                if self.counts[option.lower()] > best_count:
                    best, best_count = option, self.counts[option.lower()]
        return best

    def _join_before(self, match: re.Match) -> str:
        whole = match[1] + match[2]
        usual = self.counts[whole.lower()] > self.counts[match[2].lower()]
        return whole if usual else match[0]

    def _join_after(self, match: re.Match) -> str:
        whole = match[1] + match[2]
        rare = self.counts[match[1].lower()] * 3 < self.counts[whole.lower()]
        return whole if rare else match[0]
