"""The built-in problem: its evaluator must accept honest codecs and reject cheats."""

import importlib.util
from collections.abc import Callable
from pathlib import Path

import pytest

from evolab import evaluate, find_problem

PROBLEM = "log-compression"
EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / PROBLEM


def static_check() -> Callable[[str], str | None]:
    spec = importlib.util.spec_from_file_location("evaluator", find_problem(PROBLEM).path / "evaluator.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    check: Callable[[str], str | None] = module.static_check
    return check


def test_baseline_is_valid_and_matches_xz() -> None:
    problem = find_problem(PROBLEM)
    result = evaluate(problem, problem.baseline_code)
    assert result.valid, result.feedback
    assert abs(result.metrics["vs_xz9e_pct"]) < 1.0


def test_published_example_beats_the_baseline() -> None:
    problem = find_problem(PROBLEM)
    baseline = evaluate(problem, problem.baseline_code)
    example = evaluate(problem, (EXAMPLES / "prefix_streams.py").read_text(encoding="utf-8"))
    assert example.valid, example.feedback
    assert example.score is not None
    assert baseline.score is not None
    assert example.score > baseline.score


@pytest.mark.parametrize(
    ("source", "reason"),
    [
        ("import os\ndef compress(d): return d\ndef decompress(d): return d\n", "import of 'os'"),
        ("def compress(d):\n    open('x', 'wb')\n    return d\ndef decompress(d): return d\n", "'open'"),
        ("def compress(d): return d.__class__\ndef decompress(d): return d\n", "__class__"),
        ("import lzma\ndef compress(d): return lzma.open\ndef decompress(d): return d\n", "'open'"),
        ("def compress(d): return d\n", "missing"),
        ("def compress(d) return d\n", "syntax error"),
    ],
)
def test_static_check_rejects(source: str, reason: str) -> None:
    message = static_check()(source)
    assert message is not None
    assert reason in message


def test_state_cannot_leak_between_compress_and_decompress() -> None:
    stash = (
        "_STASH = {}\n"
        "def compress(d):\n    key = len(d).to_bytes(8, 'big')\n    _STASH[key] = d\n    return key\n"
        "def decompress(b):\n    return _STASH.get(b, b'')\n"
    )
    result = evaluate(find_problem(PROBLEM), stash)
    assert not result.valid
    assert "round-trip" in result.feedback


def test_non_bytes_output_is_rejected() -> None:
    result = evaluate(
        find_problem(PROBLEM), "def compress(d):\n    return 1\ndef decompress(b):\n    return b\n"
    )
    assert not result.valid
    assert "must return bytes" in result.feedback
