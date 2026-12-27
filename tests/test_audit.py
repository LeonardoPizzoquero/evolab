import json
from pathlib import Path

import pytest

from evolab import Archive, Problem
from evolab.audit import audit, new_bests
from evolab.cli import main


def scoring(dev: int, holdout: int, padding: int = 0) -> str:
    """A candidate worth `dev` on dev and `holdout` on the holdout, whose offset is 100.

    The toy evaluator calls f before it opens the data, so the candidate reads its split from the
    evaluator's own frame: exactly the kind of overfitting an audit has to expose.
    """
    return (
        "import sys\n\n\ndef f(x):\n"
        "    split = sys._getframe(1).f_locals['split']\n"
        f"    return {dev} if split == 'dev' else {holdout - 100}\n" + "#" * padding
    )


@pytest.fixture
def archive() -> Archive:
    return Archive()


def test_chain_keeps_only_new_bests(archive: Archive, toy_problem: Problem) -> None:
    for value in (3, 5, 4, 5, 8):
        archive.submit(toy_problem, scoring(value, value, padding=value))
    archive.submit(toy_problem, "def g(x):\n    return 1\n")
    assert [c.score for c in new_bests(toy_problem, archive.history(toy_problem))] == [3, 5, 8]


def test_audit_tells_real_steps_from_flattering_ones(archive: Archive, toy_problem: Problem) -> None:
    for dev, holdout in ((10, 10), (20, 18), (30, 18), (40, 15)):
        archive.submit(toy_problem, scoring(dev, holdout))
    found = audit(toy_problem, archive)
    assert [s.verdict for s in found.steps] == ["", "rises", "same", "falls"]
    assert found.kept == pytest.approx(5 / 30)
    assert found.early_enough is not None
    assert found.early_enough.id == found.steps[1].id


def test_a_version_that_breaks_on_the_holdout_is_reported(archive: Archive, toy_problem: Problem) -> None:
    archive.submit(toy_problem, scoring(1, 1))
    broken = "import sys\n\n\ndef f(x):\n    return {'dev': 9}[sys._getframe(1).f_locals['split']]\n"
    archive.submit(toy_problem, broken)
    found = audit(toy_problem, archive)
    assert found.steps[-1].verdict == "fails"
    assert found.kept is None
    assert found.early_enough is None


def test_scores_already_known_are_not_measured_again(
    archive: Archive, toy_problem: Problem, monkeypatch: pytest.MonkeyPatch
) -> None:
    archive.submit(toy_problem, scoring(1, 1))
    first = audit(toy_problem, archive)
    monkeypatch.setattr(Archive, "validate_holdout", lambda *_: pytest.fail("measured twice"))
    assert audit(toy_problem, archive) == first


def test_command(archive: Archive, toy_problem: Problem, capsys: pytest.CaptureFixture[str]) -> None:
    for dev, holdout in ((10, 10), (20, 20), (21, 19)):
        archive.submit(toy_problem, scoring(dev, holdout))
    assert main(["audit", "toy"]) == 0
    text = capsys.readouterr().out
    assert "1 rises, 1 falls" in text
    assert "82%" in text
    assert "already had 95%" in text
    assert main(["audit", "toy", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["rises"] == 1


def test_empty_archive_is_an_error(
    toy_problem: Problem, capsys: pytest.CaptureFixture[str], evolab_home: Path
) -> None:
    assert main(["audit", "toy"]) == 2
    assert "no valid candidate" in capsys.readouterr().err
