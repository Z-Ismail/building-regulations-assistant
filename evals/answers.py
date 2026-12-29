"""Asks the assistant the open questions and marks its answers. This calls a paid API.

Run with: python evals/answers.py --save answers.jsonl [--model haiku] [--budget 1.00]
A run that stops part way carries on from the saved file.
"""

import argparse
import json
import time
from dataclasses import asdict
from pathlib import Path
from statistics import median

from regs.assistant import Tools, answer
from regs.facts import contains
from regs.language import Claude, Language
from regs.questions import Question, places, read
from regs.store import Search, connect


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", type=Path, required=True)
    parser.add_argument("--model", default="haiku", choices=("haiku", "sonnet", "opus"))
    parser.add_argument("--budget", type=float, default=1.0, help="dollars; stops when reached")
    parser.add_argument("--only", nargs="+", help="question ids")
    parser.add_argument("--locked", action="store_true", help="only to check a finished version")
    args = parser.parse_args()
    rows = []
    if args.save.exists():
        rows = [json.loads(line) for line in args.save.read_text().splitlines()]
    if any(row["model"] != args.model for row in rows):
        parser.error(f"{args.save} holds answers from another model")
    done = {row["id"] for row in rows}
    language = Claude(args.model, budget=args.budget)
    tools = Tools(Search(connect()), language)
    for q in read(locked=args.locked):
        if q.id in done or (args.only and q.id not in args.only):
            continue
        try:
            row = ask(q, tools, language) | {"model": args.model}
        except RuntimeError as stop:
            print(stop)
            break
        rows.append(row)
        with args.save.open("a") as out:
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(f"{q.id:4}{'right' if row['right'] else 'WRONG':7}{row['outcome']}", flush=True)
    report(rows)


def ask(q: Question, tools: Tools, language: Language) -> dict:
    before, start = asdict(language.usage), time.perf_counter()
    result = answer(q.question, tools)
    seconds = time.perf_counter() - start
    spent = {key: value - before[key] for key, value in asdict(language.usage).items()}
    points = [asdict(source) for source in result["answer"]]
    found = [f"{p.document} {p.page}" for p in result["passages"]]
    row = {
        "id": q.id,
        "kind": q.kind,
        "outcome": result["outcome"],
        "answer": points,
        "problem": result["problem"],
        "missing": result.get("missing", ""),
        "rounds": result["round"],
        "searches": result["searches"],
        "shown": found,
        "seconds": round(seconds, 2),
    }
    return row | spent | marks(q, result["outcome"], points, found)


def marks(q: Question, outcome: str, points: list[dict], shown: list[str]) -> dict[str, bool]:
    """Code can check figures, key words and pages. It can't judge whether the wording is fair."""
    answered = outcome == "answered"
    if not q.evidence:
        return {"right": not answered}
    text = " ".join(p["text"] for p in points)
    cited = [f"{p['document']} {p['page']}" for p in points]
    facts = answered and all(contains(text, key) for key in q.keys)
    pages = answered and None not in places(q, cited)
    return {
        "right": facts and pages,
        "facts": facts,
        "pages": pages,
        "had_pages": None not in places(q, shown),
    }


def report(rows: list[dict]) -> None:
    if not rows:
        return
    asked = [r for r in rows if r["kind"] != "unanswerable"]
    trick = [r for r in rows if r["kind"] == "unanswerable"]
    lines = [
        ("needed pages were in front of the model", "had_pages", asked),
        ("right figures or key words", "facts", asked),
        ("cited every page the answer needs", "pages", asked),
        ("right on both", "right", asked),
        ("said so when the guides have no answer", "right", trick),
    ]
    print()
    for name, key, its in lines:
        print(f"{name:42}{sum(r[key] for r in its):>4} of {len(its)}")
    for outcome in ("not covered", "withheld"):
        n = sum(r["outcome"] == outcome for r in asked)
        print(f"{'answerable, but ' + outcome:42}{n:>4} of {len(asked)}")
    dollars = sum(r["dollars"] for r in rows)
    print(f"\n${dollars:.3f} in all, ${dollars / len(rows):.4f} a question, ", end="")
    print(f"typically {median(r['seconds'] for r in rows):.1f} s")


if __name__ == "__main__":
    main()
