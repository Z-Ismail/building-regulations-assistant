"""The only file that knows which language model is used, so another can be swapped in."""

import tomllib
from dataclasses import dataclass
from importlib.resources import files
from typing import Protocol, TypeVar

import anthropic
from pydantic import BaseModel, ValidationError

Shape = TypeVar("Shape", bound=BaseModel)
MAX_TOKENS = 8000  # thinking counts towards this, so it is far more than an answer needs


class NoAnswer(Exception):
    """The model was reached but gave nothing usable."""


@dataclass
class Usage:
    calls: int = 0
    read: int = 0
    written: int = 0
    dollars: float = 0.0


class Language(Protocol):
    usage: Usage

    def ask(self, instructions: str, message: str, shape: type[Shape]) -> Shape: ...


class Claude:
    def __init__(self, which: str = "haiku", budget: float = 1.0, client=None):
        """`budget` is in dollars. Once it is reached, no further call is made."""
        text = files("regs").joinpath("models.toml").read_text()
        self.spec = tomllib.loads(text)["language"][which]
        self.budget, self.usage = budget, Usage()
        self.client = client or anthropic.Anthropic()

    def ask(self, instructions: str, message: str, shape: type[Shape]) -> Shape:
        if self.usage.dollars >= self.budget:
            raise RuntimeError(f"stopped at the ${self.budget:.2f} budget")
        try:
            reply = self.client.messages.parse(
                model=self.spec["name"],
                max_tokens=MAX_TOKENS,
                system=instructions,
                messages=[{"role": "user", "content": message}],
                output_config={"effort": self.spec["effort"]},
                output_format=shape,
            )
        except ValidationError as error:
            # The reply was cut off. Its cost is unknown, so count the most it could have been.
            self._count(len(instructions + message) // 3, MAX_TOKENS)
            raise NoAnswer("the reply was cut off") from error
        self._count(reply.usage.input_tokens, reply.usage.output_tokens)
        if reply.stop_reason != "end_turn" or reply.parsed_output is None:
            raise NoAnswer(f"the model stopped early: {reply.stop_reason}")
        return reply.parsed_output

    def _count(self, read: int, written: int) -> None:
        self.usage.calls += 1
        self.usage.read += read
        self.usage.written += written
        self.usage.dollars += (read * self.spec["read"] + written * self.spec["write"]) / 1e6
