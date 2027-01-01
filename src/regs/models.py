"""The two open models behind the search: one turns text into vectors, one scores a match."""

import os
import tomllib
from functools import cached_property
from importlib.resources import files
from pathlib import Path

import httpx
import numpy as np
import onnxruntime
from tokenizers import CompiledTokenizer, Padding, Tokenizer, Truncation

QUESTION_PREFIX = "Represent this sentence for searching relevant passages: "  # from the model card
# A container may use less than one processor and still see all of its host's. Threads for every one
# of them would only get in each other's way, so a release sets this to 1. 0 means use them all.
THREADS = int(os.environ.get("REGS_THREADS", "0"))
FOLDER = Path(os.environ.get("REGS_MODELS", "data/models"))


class _Model:
    def __init__(self, role: str, folder: Path = FOLDER, batch: int = 4):
        spec = tomllib.loads(files("regs").joinpath("models.toml").read_text())[role]
        self.name, self.batch, self.max_tokens = spec["name"], batch, spec["max_tokens"]
        self.folder = folder / spec["name"].replace("/", "--") / spec["revision"][:8]
        self.base = f"https://huggingface.co/{spec['name']}/resolve/{spec['revision']}/"
        self.file = spec["file"]

    @cached_property
    def _session(self) -> onnxruntime.InferenceSession:
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = THREADS
        return onnxruntime.InferenceSession(
            str(self._download(self.file)), options, providers=["CPUExecutionProvider"]
        )

    @cached_property
    def _tokenizer(self) -> CompiledTokenizer:
        tokenizer = Tokenizer.from_file(str(self._download("tokenizer.json")))
        tokenizer.truncation = Truncation(self.max_tokens)
        tokenizer.padding = Padding()
        return tokenizer.compile()

    def _download(self, file: str) -> Path:
        path = self.folder / Path(file).name
        if not path.exists():
            if os.environ.get("REGS_OFFLINE"):  # a release carries its models with it
                raise FileNotFoundError(path)
            path.parent.mkdir(parents=True, exist_ok=True)
            partial = path.with_suffix(".part")
            with httpx.stream("GET", self.base + file, follow_redirects=True, timeout=300) as reply:
                reply.raise_for_status()
                with partial.open("wb") as out:
                    for chunk in reply.iter_bytes():
                        out.write(chunk)
            partial.rename(path)
        return path

    def download(self) -> None:
        self._download(self.file)
        self._download("tokenizer.json")

    def _run(self, inputs: list) -> np.ndarray:
        """Run in small batches of similar length, which wastes less work on padding.

        Larger ones were slower here, and used enough memory to stop a small container.
        """
        if not inputs:
            return np.empty(0)
        order = sorted(range(len(inputs)), key=lambda i: len(str(inputs[i])))
        wanted = {x.name for x in self._session.get_inputs()}
        results: list = [None] * len(inputs)
        for start in range(0, len(order), self.batch):
            chosen = order[start : start + self.batch]
            encoded = self._tokenizer.encode_batch([inputs[i] for i in chosen])
            feed = {
                "input_ids": np.array([e.ids for e in encoded]),
                "attention_mask": np.array([e.attention_mask for e in encoded]),
                "token_type_ids": np.array([e.type_ids for e in encoded]),
            }
            output = self._session.run(None, {k: v for k, v in feed.items() if k in wanted})[0]
            for i, row in zip(chosen, output, strict=True):
                results[i] = row[0]  # the first token stands for the whole text
        return np.array(results)


class Embedder(_Model):
    def __init__(self, **options):
        super().__init__("embedder", **options)

    def passages(self, texts: list[str]) -> np.ndarray:
        vectors = self._run(texts)
        return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)

    def question(self, text: str) -> np.ndarray:
        return self.passages([QUESTION_PREFIX + text])[0]


class Reranker(_Model):
    def __init__(self, **options):
        super().__init__("reranker", **options)

    def scores(self, question: str, texts: list[str]) -> np.ndarray:
        return self._run([(question, text) for text in texts])
