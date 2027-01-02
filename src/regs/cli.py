"""Command line: fetch the documents, cut them into passages, load them and search them."""

import argparse
import datetime as dt
from collections import Counter
from pathlib import Path

from regs import corpus, sources, store, wall
from regs.models import Embedder, Reranker

DATA = Path("data")


def main() -> None:
    parser = argparse.ArgumentParser(prog="regs", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("fetch", help="download the 24 guides and check they are the right edition")
    commands.add_parser("passages", help="turn the PDFs into data/passages.jsonl")
    commands.add_parser("wall", help="draw every page small, for the house on the web page")
    commands.add_parser("models", help="download the two search models")
    commands.add_parser("load", help="put the passages into Postgres")
    search = commands.add_parser("search", help="show the passages found for a question")
    search.add_argument("question")
    search.add_argument("--mode", default="reranked", choices=store.MODES)
    search.add_argument("--day", type=dt.date.fromisoformat, help="rules in force on this date")
    ask = commands.add_parser("ask", help="answer a question from the guides (calls a paid API)")
    ask.add_argument("question")
    ask.add_argument("--model", default="haiku", choices=("haiku", "sonnet", "opus"))
    ask.add_argument("--day", type=dt.date.fromisoformat, help="rules in force on this date")
    serve = commands.add_parser("serve", help="open the web page on this computer")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument(
        "--model",
        choices=("haiku", "sonnet", "opus"),
        help="write new answers with this model (calls a paid API); saved examples if left out",
    )
    serve.add_argument("--budget", type=float, default=1.0, help="dollars; stops when reached")
    serve.add_argument(
        "--public",
        metavar="ADDRESS",
        nargs="+",
        default=[],
        help="let anyone in, at these addresses",
    )
    args = parser.parse_args()
    if args.command == "fetch":
        sources.fetch(DATA / "pdf")
        print(f"{len(sources.documents())} guides are in {DATA / 'pdf'}")
    elif args.command == "passages":
        made = corpus.make(DATA / "pdf", DATA / "passages.jsonl")
        kinds = Counter(p.kind for p in made)
        print(f"{len(made)} passages ({kinds['table']} of them tables) from {_docs(made)} guides")
    elif args.command == "wall":
        print(f"{wall.draw(DATA / 'pdf', DATA / 'wall.webp')} pages are in {DATA / 'wall.webp'}")
    elif args.command == "models":
        for model in (Embedder(), Reranker()):
            model.download()
            print(f"{model.name} is in {model.folder}")
    elif args.command == "load":
        passages = corpus.read(DATA / "passages.jsonl")
        store.prepare()
        store.load(store.connect(), passages, Embedder())
        print(f"{len(passages)} passages loaded")
    elif args.command == "search":
        found = store.Search(store.connect())(args.question, mode=args.mode, day=args.day)
        for hit in found:
            where = f"Approved Document {hit.document}, page {hit.page}"
            print(f"\n{where} ({', '.join(hit.refs)})\n{hit.text[:300]}")
    elif args.command == "ask":
        # Imported here so that the free commands don't need an API account.
        from regs.assistant import Tools, answer
        from regs.language import Claude

        language = Claude(args.model)
        tools = Tools(store.Search(store.connect()), language)
        result = answer(args.question, tools, args.day)
        for source in result["answer"]:
            print(f"{source.text}\n  Approved Document {source.document}, page {source.page}\n")
        if not result["answer"]:
            print("I can't answer that from the Approved Documents.")
        elif result["missing"]:
            print(f"Not answered: {result['missing']}")
        print(f"${language.usage.dollars:.4f}")
    elif args.command == "serve":
        import uvicorn

        from regs import watch, web
        from regs.assistant import Tools
        from regs.language import Claude

        if args.public and args.model:
            parser.error("--public can't be used with --model, or strangers could spend money")
        watch.start()
        search = store.Search(store.connect())
        search("warm up")  # read the models now, so that the first visitor doesn't wait for them
        language = Claude(args.model, budget=args.budget) if args.model else web.Saved()
        app = web.create(Tools(search, language), DATA / "pdf", public=args.public)
        print(f"Open http://localhost:{args.port}")
        host = "0.0.0.0" if args.public else "127.0.0.1"
        uvicorn.run(app, host=host, port=args.port, log_level="warning")


def _docs(passages) -> int:
    return len({p.document for p in passages})
