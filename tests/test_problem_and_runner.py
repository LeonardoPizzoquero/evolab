from dataclasses import replace
from pathlib import Path

import pytest

from evolab import Problem, evaluate, find_problem, list_problems


def test_builtin_problem_is_listed() -> None:
    assert "log-compression" in [p.name for p in list_problems()]


def test_unknown_problem_names_the_available_ones() -> None:
    with pytest.raises(KeyError, match="log-compression"):
        find_problem("does-not-exist")


def test_extra_problem_dirs_are_discovered(toy_problem: Problem) -> None:
    assert toy_problem.title == "Toy"
    assert toy_problem.direction == "maximize"
    assert toy_problem.better(2, 1)
    assert "Define f(x)" in toy_problem.statement
    assert "return x" in toy_problem.baseline_code


def test_static_data_folder_is_copied_once(toy_problem: Problem) -> None:
    data = toy_problem.ensure_data()
    assert (data / "dev" / "offset.txt").read_text() == "0"
    assert (data / ".ready").exists()


def test_problem_without_data_or_prepare_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    broken = tmp_path / "problems" / "broken"
    broken.mkdir(parents=True)
    (broken / "problem.toml").write_text('name = "broken"\n')
    monkeypatch.setenv("EVOLAB_PROBLEMS", str(tmp_path / "problems"))
    with pytest.raises(FileNotFoundError, match=r"neither prepare\.py nor data"):
        find_problem("broken").ensure_data()


def test_invalid_direction_is_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bad = tmp_path / "problems" / "bad"
    bad.mkdir(parents=True)
    (bad / "problem.toml").write_text('name = "bad"\ndirection = "sideways"\n')
    monkeypatch.setenv("EVOLAB_PROBLEMS", str(tmp_path / "problems"))
    with pytest.raises(ValueError, match="direction"):
        list_problems()


def test_runner_scores_dev_and_holdout_separately(toy_problem: Problem) -> None:
    code = "def f(x):\n    return 2 * x\n"
    assert evaluate(toy_problem, code, "dev").score == 6
    assert evaluate(toy_problem, code, "holdout").score == 106


def test_runner_rejects_unknown_split(toy_problem: Problem) -> None:
    with pytest.raises(ValueError, match="split"):
        evaluate(toy_problem, "def f(x): return x\n", "test")


def test_crashing_candidate_is_invalid_not_fatal(toy_problem: Problem) -> None:
    result = evaluate(toy_problem, "def f(x):\n    raise RuntimeError('boom')\n")
    assert not result.valid
    assert result.score is None
    assert "boom" in result.feedback


def test_hanging_candidate_times_out(toy_problem: Problem) -> None:
    impatient = replace(toy_problem, timeout_s=3)
    result = evaluate(impatient, "import time\ndef f(x):\n    time.sleep(30)\n")
    assert not result.valid
    assert "timeout" in result.feedback


def test_candidate_that_kills_the_process_is_invalid(toy_problem: Problem) -> None:
    result = evaluate(toy_problem, "import os\ndef f(x):\n    os._exit(3)\n")
    assert not result.valid
    assert "exit 3" in result.feedback
