"""The web page: ask a question, watch each step, and check the answer against the guide."""

import datetime as dt
import json
import time
from collections.abc import Iterator
from functools import lru_cache
from importlib.resources import files
from pathlib import Path
from threading import Lock

import anthropic
from fastapi import FastAPI, HTTPException
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import HTMLResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from regs.assistant import Tools, steps
from regs.picture import draw
from regs.sources import documents
from regs.web.saved import Saved

HOSTS = ["localhost", "127.0.0.1", "testserver"]  # only this computer may use the page


class Ask(BaseModel):
    question: str = Field(min_length=3, max_length=400)


def create(tools: Tools, pdfs: Path) -> FastAPI:
    app = FastAPI(title="Building Regulations Assistant", docs_url=None, redoc_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=HOSTS)
    guides = {d.code: d for d in documents()}
    saved = tools.language if isinstance(tools.language, Saved) else None
    one_at_a_time = Lock()  # so that the cost and time shown belong to one question

    @lru_cache(maxsize=64)
    def picture(document: str, number: int, quote: str) -> bytes:
        return draw(guides[document].path(pdfs), number, quote)

    @app.get("/", response_class=HTMLResponse)
    def home() -> str:
        return files("regs.web").joinpath("page.html").read_text(encoding="utf-8")

    @app.get("/start")
    def start() -> dict:
        """What the page needs before a question is asked."""
        examples = saved.questions if saved else EXAMPLES
        names = {code: {"title": d.title, "url": d.url} for code, d in guides.items()}
        return {"saved": bool(saved), "examples": examples, "guides": names}

    @app.get("/guide/{document}/{number}")
    def guide(document: str, number: int, quote: str = "") -> Response:
        if document not in guides or len(quote) > 2000:
            raise HTTPException(404)
        try:
            image = picture(document, number, quote)
        except (IndexError, FileNotFoundError) as error:
            raise HTTPException(404) from error
        return Response(image, media_type="image/png", headers={"Cache-Control": "max-age=3600"})

    @app.post("/ask")
    def ask(body: Ask) -> StreamingResponse:
        def lines() -> Iterator[str]:
            with one_at_a_time:
                for event in events(body.question.strip(), tools):
                    yield json.dumps(event, ensure_ascii=False) + "\n"

        return StreamingResponse(lines(), media_type="application/x-ndjson")

    return app


EXAMPLES = [
    "How high should the railing on my balcony be?",
    "How big does a bedroom window have to be to climb out of in a fire?",
    "How close to the bath can I put a normal socket?",
    "How high can I build my garden fence without permission?",
]


def events(question: str, tools: Tools) -> Iterator[dict]:
    """One line for each step as it finishes, then the answer."""
    began, before = time.perf_counter(), tools.language.usage.dollars
    if isinstance(tools.language, Saved) and question not in tools.language.questions:
        hits = tools.search(question, limit=10, day=dt.date.today())
        pages = {(hit.document, hit.page): hit for hit in reversed(hits)}  # keep each page's best
        yield {"step": "found", "pages": [_page(h) for h in hits if h in pages.values()][:5]}
        return
    try:
        for step, state in steps(question, tools):
            if step == "plan":
                yield {"step": step, "searches": state["searches"]}
            elif step == "search":
                yield {"step": step, "passages": len(state["passages"])}
            elif step == "write":
                yield {"step": step, "round": state["round"]}
            elif state["outcome"] != "answered":
                yield {"step": step, "outcome": state["outcome"], "problem": state["problem"]}
            else:
                yield {"step": step, "outcome": "answered"}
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


def _page(hit) -> dict:
    keep = ("document", "page", "pdf_page", "heading")
    return {key: getattr(hit, key) for key in keep}
