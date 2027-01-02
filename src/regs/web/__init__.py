"""The web page: ask a question, watch each step, and check the answer against the guide."""

import datetime as dt
import json
import logging
import time
from collections.abc import Iterator, Sequence
from functools import lru_cache
from importlib.resources import files
from itertools import accumulate
from pathlib import Path
from threading import BoundedSemaphore

import anthropic
from fastapi import FastAPI, HTTPException
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, HTMLResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from regs.assistant import Tools, steps
from regs.picture import draw, places
from regs.sources import documents
from regs.wall import ACROSS
from regs.watch import count, step
from regs.web.saved import Saved

log = logging.getLogger(__name__)

HOSTS = ["localhost", "127.0.0.1", "testserver"]  # only this computer, unless named
AT_ONCE = 6  # questions answered together; the rest wait their turn
PATIENCE = 10  # seconds that a question waits before the visitor is asked to try again
BROKEN = "The search isn't working at the moment. Try again in a few minutes."
BUSY = "Many people are asking at the moment. Try again in a minute."


class Ask(BaseModel):
    question: str = Field(min_length=3, max_length=400)


def create(
    tools: Tools,
    pdfs: Path,
    public: Sequence[str] = (),
    at_once: int = AT_ONCE,
    patience: float = PATIENCE,
) -> FastAPI:
    """`public` lists the web addresses that anyone may use. Without it, only this computer can."""
    app = FastAPI(title="AI Building Regulations Assistant", docs_url=None, redoc_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[*HOSTS, *public])
    guides = {d.code: d for d in documents()}
    saved = tools.language if isinstance(tools.language, Saved) else None
    if public and not saved:
        raise ValueError("a public page may only use saved answers, or strangers could spend money")
    # With a paid model, one at a time, so that the cost and time shown belong to one question.
    turns = BoundedSemaphore(at_once if saved else 1)

    @lru_cache(maxsize=64)
    def picture(document: str, number: int, quote: str) -> bytes:
        return draw(guides[document].path(pdfs), number, quote)

    @lru_cache(maxsize=256)
    def marks(document: str, number: int, quote: str) -> list:
        return places(guides[document].path(pdfs), number, quote)

    app.mount("/files", StaticFiles(directory=str(files("regs.web").joinpath("files"))))

    @app.get("/", response_class=HTMLResponse)
    def home() -> str:
        return files("regs.web").joinpath("page.html").read_text(encoding="utf-8")

    @app.get("/health")
    def health() -> dict:
        """Azure asks this before sending visitors here."""
        if not tools.search.ready():
            raise HTTPException(503, "the database isn't answering")
        return {"ready": True}

    @app.get("/start")
    def start() -> dict:
        """What the page needs before a question is asked."""
        before = accumulate((d.pages for d in guides.values()), initial=0)
        return {
            "saved": bool(saved),
            "across": ACROSS,
            "guides": {
                code: {"title": d.title, "url": d.url, "first": first, "pages": d.pages}
                for (code, d), first in zip(guides.items(), before, strict=False)
            },
            "examples": [
                {"label": label, "question": question} for question, label in Saved().labels.items()
            ],
        }

    @app.get("/wall.webp")
    def wall() -> Response:
        """Every page of every guide, small, in one picture."""
        path = pdfs.parent / "wall.webp"
        if not path.exists():
            raise HTTPException(404)
        return FileResponse(path, headers={"Cache-Control": "max-age=86400"})

    @app.get("/guide/{document}/{number}")
    def guide(document: str, number: int, quote: str = "") -> Response:
        if document not in guides or len(quote) > 2000:
            raise HTTPException(404)
        try:
            image = picture(document, number, quote)
        except (IndexError, FileNotFoundError) as error:
            raise HTTPException(404) from error
        return Response(image, media_type="image/png", headers={"Cache-Control": "max-age=3600"})

    @app.get("/marks/{document}/{number}")
    def marked(document: str, number: int, quote: str = "") -> list:
        """Where a quote is on its page, one box for each line."""
        if document not in guides or len(quote) > 2000:
            raise HTTPException(404)
        try:
            return marks(document, number, quote)
        except (IndexError, FileNotFoundError) as error:
            raise HTTPException(404) from error

    @app.post("/ask")
    def ask(body: Ask) -> StreamingResponse:
        def lines() -> Iterator[str]:
            if not turns.acquire(timeout=patience if saved else -1):
                count("ask.busy")
                yield json.dumps({"step": "error", "why": BUSY}) + "\n"
                return
            try:
                with step("ask", trace_it=False):
                    for event in events(body.question.strip(), tools):
                        yield json.dumps(event, ensure_ascii=False) + "\n"
            except Exception:
                log.exception("a question could not be answered")
                count("ask.failed")
                yield json.dumps({"step": "error", "why": BROKEN}) + "\n"
            finally:
                turns.release()

        return StreamingResponse(lines(), media_type="application/x-ndjson")

    return app


def events(question: str, tools: Tools) -> Iterator[dict]:
    """One line for each step as it finishes, then the answer."""
    began, before = time.perf_counter(), tools.language.usage.dollars
    if isinstance(tools.language, Saved) and question not in tools.language.questions:
        hits = tools.search(question, limit=10, day=dt.date.today())
        pages = {(hit.document, hit.page): hit for hit in reversed(hits)}  # keep each page's best
        yield _searched("search", hits, getattr(hits, "close", ()))
        yield {"step": "found", "pages": [_page(h) for h in hits if h in pages.values()][:5]}
        return
    try:
        for name, state in steps(question, tools):
            if name == "plan":
                yield {"step": name, "searches": state["searches"]}
            elif name == "search":
                yield _searched(name, state["passages"], state["close"])
            elif name == "write":
                yield {"step": name, "round": state["round"]}
            elif state["outcome"] != "answered":
                yield {"step": name, "outcome": state["outcome"], "problem": state["problem"]}
            else:
                yield {"step": name, "outcome": "answered"}
    except (anthropic.APIError, RuntimeError) as error:
        spent = isinstance(error, RuntimeError)
        yield {"step": "error", "why": str(error) if spent else "the language model can't be used"}
        return
    yield {
        "step": "done",
        "outcome": state["outcome"],
        "points": [vars(source) for source in state["answer"]],
        "missing": state.get("missing", ""),
        "seconds": round(time.perf_counter() - began, 1),
        "dollars": round(tools.language.usage.dollars - before, 5),
    }


def _searched(name: str, hits: Sequence, close) -> dict:
    """How many passages will be read, the pages they are on, and the pages that came close."""
    read = {(hit.document, hit.pdf_page) for hit in hits}
    return {
        "step": name,
        "passages": len(hits),
        "read": sorted(read),
        "close": sorted(read.union(close)),
    }


def _page(hit) -> dict:
    keep = ("document", "page", "pdf_page", "heading")
    return {key: getattr(hit, key) for key in keep}
