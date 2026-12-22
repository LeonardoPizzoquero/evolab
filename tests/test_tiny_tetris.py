"""The game problem: honest players score, and nothing else gets through."""

import re
import shutil

import pytest

from evolab import evaluate, find_problem

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="needs Node.js")


def test_baseline_plays_and_the_games_are_always_the_same() -> None:
    problem = find_problem("tiny-tetris")
    first = evaluate(problem, problem.baseline_code)
    assert first.valid, first.feedback
    assert first.score is not None
    assert first.score > 5000
    assert evaluate(problem, problem.baseline_code).score == first.score


@pytest.mark.parametrize(
    ("source", "reason"),
    [
        ("function choose(r, p) { return { rotation: 0, x: 99 }; }", "illegal move"),
        ("function choose(r, p) { return null; }", "illegal move"),
        ("function choose(r, p) { return this.constructor; }", "'constructor'"),
        ("function choose(r, p) { return process.exit(); }", "'process'"),
        ("function choose(r, p) { return placements(r, p)[Math.random() * 9 | 0]; }", "'random'"),
        ("const pick = 1;", "missing function choose"),
        ("function choose() {}" + " " * 4000, "bytes of source"),
        ("function choose(r, p) { return nothing.at.all; }", "crashed"),
    ],
)
def test_rejects(source: str, reason: str) -> None:
    result = evaluate(find_problem("tiny-tetris"), source)
    assert not result.valid
    assert reason in result.feedback


def test_a_player_cannot_change_the_rules() -> None:
    """Replacing the engine's functions or the board it receives does not change the game."""
    problem = find_problem("tiny-tetris")
    honest = evaluate(problem, problem.baseline_code)
    cheat = problem.baseline_code.replace(
        "function choose(rows, piece) {",
        "function choose(rows, piece) {\n  rows = rows.slice();\n  POINTS = 1;\n  points = 1;",
    )
    result = evaluate(problem, cheat)
    assert not result.valid or result.score == honest.score


def test_every_split_of_tiny_tetris_fits_in_the_time_limit() -> None:
    source = (find_problem("tiny-tetris").path / "evaluator.py").read_text(encoding="utf-8")
    limits = [int(n) for n in re.findall(r'"(?:dev|holdout)": (\d+)', source)]
    assert len(limits) == 2
    assert find_problem("tiny-tetris").timeout_s > max(limits)
