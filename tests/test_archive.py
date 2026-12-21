from pathlib import Path

import pytest

from evolab import Archive, Problem


def code_returning(value: int) -> str:
    return f"def f(x):\n    return {value}\n"


@pytest.fixture
def archive(tmp_path: Path) -> Archive:
    return Archive(tmp_path / "archive.db")


def test_identical_code_is_not_reevaluated(archive: Archive, toy_problem: Problem) -> None:
    first, cached_first = archive.submit(toy_problem, code_returning(5), author="a")
    second, cached_second = archive.submit(toy_problem, code_returning(5) + "\n\n", author="b")
    assert not cached_first
    assert cached_second
    assert first.id == second.id


def test_leaderboard_orders_by_direction_and_skips_invalid(archive: Archive, toy_problem: Problem) -> None:
    for value in (4, 9, 1):
        archive.submit(toy_problem, code_returning(value))
    archive.submit(toy_problem, "def g(x):\n    return 1\n")  # invalid: no f
    top = archive.top(toy_problem, 10)
    assert [c.score for c in top] == [9, 4, 1]
    assert archive.stats(toy_problem) == {"submitted": 4, "valid": 3}


def test_lineage_and_notes_are_kept(archive: Archive, toy_problem: Problem) -> None:
    parent, _ = archive.submit(toy_problem, code_returning(1), note="baseline")
    child, _ = archive.submit(
        toy_problem, code_returning(2), parent_id=parent.id, author="agent", note="double"
    )
    stored = archive.get(child.id)
    assert stored.parent_id == parent.id
    assert stored.summary()["note"] == "double"
    assert stored.metrics == {"f3": 2}


def test_sample_parents_starts_with_the_best_and_has_no_duplicates(
    archive: Archive, toy_problem: Problem
) -> None:
    assert archive.sample_parents(toy_problem, 3) == []
    for value in range(10):
        archive.submit(toy_problem, code_returning(value))
    parents = archive.sample_parents(toy_problem, 4, seed=1)
    assert parents[0].score == 9
    assert len({p.id for p in parents}) == 4


def test_holdout_validation_is_stored(archive: Archive, toy_problem: Problem) -> None:
    candidate, _ = archive.submit(toy_problem, code_returning(7))
    result = archive.validate_holdout(toy_problem, candidate.id)
    assert result.score == 107
    assert archive.get(candidate.id).holdout == 107


def test_unknown_candidate(archive: Archive) -> None:
    with pytest.raises(KeyError, match="no candidate"):
        archive.get(999)
