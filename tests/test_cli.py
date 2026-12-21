import io
import json
from pathlib import Path
from typing import Any

import pytest

from evolab import Problem
from evolab.cli import main


def run_json(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, Any]:
    code = main([*argv, "--json"])
    return code, json.loads(capsys.readouterr().out)


@pytest.fixture
def candidate_file(tmp_path: Path) -> Path:
    path = tmp_path / "candidate.py"
    path.write_text("def f(x):\n    return 3 * x\n")
    return path


def test_problems_and_show(capsys: pytest.CaptureFixture[str], toy_problem: Problem) -> None:
    code, problems = run_json(capsys, "problems")
    assert code == 0
    assert {"log-compression", "toy"} <= {p["name"] for p in problems}

    assert main(["show", "toy"]) == 0
    assert "Define f(x)" in capsys.readouterr().out


def test_eval_does_not_store(
    capsys: pytest.CaptureFixture[str], toy_problem: Problem, candidate_file: Path
) -> None:
    code, result = run_json(capsys, "eval", "toy", str(candidate_file))
    assert code == 0
    assert result["score"] == 9
    _, board = run_json(capsys, "top", "toy")
    assert board["stats"]["submitted"] == 0


def test_eval_reads_stdin(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, toy_problem: Problem
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO("def f(x):\n    return x\n"))
    code, result = run_json(capsys, "eval", "toy", "-")
    assert code == 0
    assert result["score"] == 3


def test_submit_top_get_validate(
    capsys: pytest.CaptureFixture[str], toy_problem: Problem, candidate_file: Path
) -> None:
    code, submitted = run_json(capsys, "submit", "toy", str(candidate_file), "--note", "triple")
    assert code == 0
    assert submitted["is_best"]
    assert not submitted["cached"]

    assert main(["top", "toy"]) == 0
    assert "triple" in capsys.readouterr().out

    code, stored = run_json(capsys, "get", str(submitted["id"]))
    assert code == 0
    assert "3 * x" in stored["code"]

    code, holdout = run_json(capsys, "validate", str(submitted["id"]))
    assert code == 0
    assert holdout["score"] == 109


def test_invalid_candidate_exits_1(
    capsys: pytest.CaptureFixture[str], toy_problem: Problem, tmp_path: Path
) -> None:
    bad = tmp_path / "bad.py"
    bad.write_text("def g(x):\n    return x\n")
    assert main(["submit", "toy", str(bad)]) == 1
    assert "missing f(x)" in capsys.readouterr().out


def test_unknown_problem_exits_2(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["show", "nope"]) == 2
    assert capsys.readouterr().err.startswith("error: unknown problem")
