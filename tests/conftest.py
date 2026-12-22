"""Shared fixtures.

* The log-compression data is generated once per session and copied into a
  fresh EVOLAB_HOME for every test, so archives never leak between tests.
* ``toy_problem`` is a tiny problem (score = f(3) for a candidate's f) that
  evaluates in milliseconds, for testing the machinery rather than a domain.
"""

from __future__ import annotations

import shutil
import textwrap
from pathlib import Path

import pytest

from evolab import Problem, find_problem

LOG_PROBLEM = "log-compression"

TOY_EVALUATOR = textwrap.dedent(
    """
    import importlib.util
    import time


    def evaluate(candidate, data_dir, split, workdir):
        spec = importlib.util.spec_from_file_location("candidate", candidate)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        if not hasattr(module, "f"):
            return {"valid": False, "feedback": "missing f(x)"}
        value = module.f(3)
        offset = int((open(f"{data_dir}/{split}/offset.txt").read()))
        feedback = f"f(3) = {value}"
        return {"valid": True, "score": value + offset, "metrics": {"f3": value}, "feedback": feedback}
    """
)


@pytest.fixture(scope="session")
def prepared_data(tmp_path_factory: pytest.TempPathFactory) -> Path:
    home = tmp_path_factory.mktemp("prepared-home")
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("EVOLAB_HOME", str(home))
        find_problem(LOG_PROBLEM).ensure_data()
    return home / "data"


@pytest.fixture(autouse=True)
def evolab_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, prepared_data: Path) -> Path:
    home = tmp_path / "home"
    shutil.copytree(prepared_data, home / "data")
    monkeypatch.setenv("EVOLAB_HOME", str(home))
    monkeypatch.delenv("EVOLAB_PROBLEMS", raising=False)
    return home


@pytest.fixture
def toy_problem(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Problem:
    root = tmp_path / "extra-problems"
    toy = root / "toy"
    for split, offset in (("dev", 0), ("holdout", 100)):
        (toy / "data" / split).mkdir(parents=True)
        (toy / "data" / split / "offset.txt").write_text(str(offset))
    (toy / "problem.toml").write_text(
        'name = "toy"\ntitle = "Toy"\nsummary = "maximize f(3)"\ndirection = "maximize"\ntimeout_s = 60\n'
        'context = ["helpers.py"]\n'
    )
    (toy / "helpers.py").write_text("def double(x):\n    return 2 * x\n")
    (toy / "README.md").write_text("# toy\nDefine f(x).\n")
    (toy / "evaluator.py").write_text(TOY_EVALUATOR)
    (toy / "baseline.py").write_text("def f(x):\n    return x\n")
    monkeypatch.setenv("EVOLAB_PROBLEMS", str(root))
    return find_problem("toy")
