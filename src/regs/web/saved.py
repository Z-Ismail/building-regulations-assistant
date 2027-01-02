"""Stands in for the language model with saved replies, so the page can be tried for free.

The search, the check and the pages shown are real. Only the model's part is saved.
"""

import re
import tomllib
from importlib.resources import files

from pydantic import BaseModel

from regs.assistant import Draft, Point, Searches
from regs.facts import quoted
from regs.language import NoAnswer, Usage

PASSAGE = re.compile(
    r'<passage number="(\d+)" from="Approved Document (\w+): [^"]*, page (\w+)" heading="[^\n]*">'
    r"\n(.*?)\n</passage>",
    re.DOTALL,
)


class Saved:
    def __init__(self):
        text = files("regs.web").joinpath("saved.toml").read_text(encoding="utf-8")
        self.replies = {entry["question"]: entry for entry in tomllib.loads(text)["reply"]}
        self.labels = {question: reply["label"] for question, reply in self.replies.items()}
        self.questions, self.usage = list(self.replies), Usage()

    def ask(self, instructions: str, message: str, shape: type[BaseModel]) -> BaseModel:
        question = re.search(r"^Question: (.+)$", message, re.MULTILINE)[1]
        reply = self.replies.get(question)
        if reply is None:
            raise NoAnswer("there is no saved answer to this question")
        if shape is Searches:
            return Searches(searches=reply["searches"])
        points = [self._point(point, message) for point in reply.get("points", [])]
        return Draft(covered=bool(points), points=points, missing=reply.get("missing", ""))

    def _point(self, point: dict, message: str) -> Point:
        """The passages come from a live search, so find the one that holds the quote."""
        for number, document, page, text in PASSAGE.findall(message):
            if f"{document} {page}" == point["page"] and quoted(text, point["quote"]):
                return Point(text=point["text"], quote=point["quote"], passage=int(number))
        raise NoAnswer(f"the search didn't find page {point['page']}")
