"""Command line: fetch the documents, cut them into passages, load them and search them."""

import argparse
import datetime as dt
from collections import Counter
from pathlib import Path

from regs import corpus, sources, store
from regs.models import Embedder

DATA = Path("data")


def main() -> None:
    parser = argparse.ArgumentParser(prog="regs", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("fetch", help="download the 24 guides and check they are the right edition")
    commands.add_parser("passages", help="turn the PDFs into data/passages.jsonl")
    commands.add_parser("load", help="put the passages into Postgres")
    search = commands.add_parser("search", help="show the passages found for a question")
    search.add_argument("question")
    search.add_argument("--mode", default="reranked", choices=store.MODES)
    search.add_argument("--day", type=dt.date.fromisoformat, help="rules in force on this date")
    args = parser.parse_args()
    if args.command == "fetch":
        sources.fetch(DATA / "pdf")
        print(f"{len(sources.documents())} guides are in {DATA / 'pdf'}")
    elif args.command == "passages":
        made = corpus.make(DATA / "pdf", DATA / "passages.jsonl")
        kinds = Counter(p.kind for p in made)
        print(f"{len(made)} passages ({kinds['table']} of them tables) from {_docs(made)} guides")
    elif args.command == "load":
        passages = corpus.read(DATA / "passages.jsonl")
        store.load(store.connect(), passages, Embedder())
        print(f"{len(passages)} passages loaded")
    elif args.command == "search":
        found = store.Search(store.connect())(args.question, mode=args.mode, day=args.day)
        for hit in found:
            where = f"Approved Document {hit.document}, page {hit.page}"
            print(f"\n{where} ({', '.join(hit.refs)})\n{hit.text[:300]}")


def _docs(passages) -> int:
    return len({p.document for p in passages})
