"""The rule that refuses a release whose search is worse than the last one."""

import sys
import tomllib
from pathlib import Path

HERE = Path(__file__).parent.parent / "evals"
sys.path.insert(0, str(HERE))
from search import shortfalls  # noqa: E402

ROWS = [
    {"id": "a", "mode": "both", "found": 1.0, "first": 1.0},
    {"id": "b", "mode": "both", "found": 1.0, "first": 0.0},
]


def test_as_good_as_the_last_release_passes():
    assert shortfalls(ROWS, {"both": {"found": 2, "first": 1}}) == []


def test_a_worse_search_is_refused_and_names_what_it_missed():
    assert shortfalls(ROWS, {"both": {"found": 2, "first": 2}}) == [
        "- both, first: 1, and it was 2. Missed: b"
    ]


def test_a_search_that_was_not_run_does_not_pass():
    assert shortfalls(ROWS, {"reranked": {"found": 1}})


def test_the_figures_in_the_readme_are_the_ones_that_are_held():
    least = tomllib.loads((HERE / "least.toml").read_text())
    readme = (HERE.parent / "README.md").read_text()
    assert f"| **{least['reranked']['found']}** | **{least['reranked']['first']}** |" in readme
    assert f"| {least['both']['found']} | {least['both']['first']} |" in readme
