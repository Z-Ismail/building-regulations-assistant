"""Compares four ways of searching on the open questions: does the right page come back?

Run with: python evals/search.py [--locked] [--save results.json]
"""

import argparse
import json
import time
from collections import defaultdict
from pathlib import Path
from statistics import mean, median

from regs.questions import marks, read
from regs.store import MODES, Search, connect


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--locked", action="store_true", help="only to check a finished version")
    parser.add_argument("--save", type=Path)
    parser.add_argument("--mode", nargs="+", default=MODES, choices=MODES)
    args = parser.parse_args()
    questions = [q for q in read(locked=args.locked) if q.evidence]
    search = Search(connect())
    search("warm up")
    rows = []
    for mode in args.mode:
        for q in questions:
            start = time.perf_counter()
            hits = search(q.question, mode=mode)
            seconds = time.perf_counter() - start
            pages = [f"{h.document} {h.page}" for h in hits]
            row = {"id": q.id, "kind": q.kind, "mode": mode, "pages": pages, "seconds": seconds}
            rows.append(row | marks(q, pages))
    report(rows)
    if args.save:
        args.save.write_text(json.dumps(rows, indent=1))


def report(rows: list[dict]) -> None:
    groups = defaultdict(list)
    for row in rows:
        groups[row["mode"]].append(row)
    print(f"{'search':10}{'found in 8':>12}{'at the top':>12}{'mean rank':>11}{'median ms':>11}")
    for mode, its in groups.items():
        found, first = sum(r["found"] for r in its), sum(r["first"] for r in its)
        rank, ms = mean(r["rank"] for r in its), median(r["seconds"] for r in its) * 1000
        size = f"of {len(its)}"
        print(f"{mode:10}{found:>6.0f} {size}{first:>6.0f} {size}{rank:>11.2f}{ms:>11.0f}")


if __name__ == "__main__":
    main()
