"""How many visitors can one copy of the page serve? Asks the open questions, more and more at once.

Run with: python evals/load.py http://localhost:8000 [--visitors 1 2 4 8 16]
Only the search and saved answers are used, so it costs nothing.
"""

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from itertools import cycle, islice
from statistics import median

import httpx

from regs.questions import read


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("page")
    parser.add_argument("--visitors", type=int, nargs="+", default=[1, 2, 4, 8, 16])
    args = parser.parse_args()
    questions = [q.question for q in read()]
    print(f"{'visitors':>8}{'a second':>10}{'median s':>10}{'worst s':>9}{'turned away':>13}")
    with httpx.Client(base_url=args.page, timeout=90) as web:
        for visitors in args.visitors:
            asked = list(islice(cycle(questions), max(12, visitors * 3)))
            start = time.perf_counter()
            with ThreadPoolExecutor(visitors) as crowd:
                done = list(crowd.map(lambda question: ask(web, question), asked))
            each = len(asked) / (time.perf_counter() - start)
            seconds, away = [s for s, _ in done], sum(turned for _, turned in done)
            print(
                f"{visitors:>8}{each:>10.2f}{median(seconds):>10.1f}{max(seconds):>9.1f}"
                f"{away:>6} of {len(asked)}",
                flush=True,
            )


def ask(web: httpx.Client, question: str) -> tuple[float, bool]:
    start = time.perf_counter()
    reply = web.post("/ask", json={"question": question}).raise_for_status()
    last = json.loads(reply.text.splitlines()[-1])
    return time.perf_counter() - start, last["step"] == "error"


if __name__ == "__main__":
    main()
