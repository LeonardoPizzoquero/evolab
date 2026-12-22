"""Which family, parents and kind of change each generation gets."""

from __future__ import annotations

import random
import re
import sqlite3
from dataclasses import replace

import pytest

from evolab import Problem
from evolab.archive import Archive, Candidate
from evolab.evolve import EvolveConfig, build_prompt, evolve
from evolab.search import (
    KINDS,
    MIN_WEIGHT,
    SearchConfig,
    kind_weights,
    plan_generation,
    record_notes,
    target_score,
)


def candidate(cid: int, score: float | None, kind: str = "refine", branch: int = 0) -> Candidate:
    return Candidate(
        id=cid,
        problem="toy",
        parent_id=None,
        code=f"x = {cid}\n",
        valid=score is not None,
        score=score,
        metrics={},
        feedback="",
        holdout=None,
        author="evolve",
        note=f"note {cid}",
        created_at=0.0,
        kind=kind,
        branch=branch,
    )


BASELINE = candidate(1, 10.0, kind="", branch=0)
ONE = SearchConfig(families=1, patience=3)
TWO = SearchConfig(families=2, patience=3)


def plan(problem: Problem, history: list[Candidate], config: SearchConfig, index: int = 0):
    return plan_generation(problem, history, config, index, seed=1)


def test_every_family_starts_from_the_baseline(toy_problem: Problem) -> None:
    history = [BASELINE, candidate(2, 50.0, branch=0)]
    first = plan(toy_problem, history, TWO, index=1)
    assert first.branch == 1
    assert [p.id for p in first.parents] == [1]


def test_families_do_not_see_each_other(toy_problem: Problem) -> None:
    history = [
        BASELINE,
        candidate(2, 50.0, branch=0),
        candidate(3, 20.0, branch=1),
        candidate(4, 19.0, branch=1),
    ]
    for index in (1, 3, 5):
        made = plan(toy_problem, history, TWO, index)
        assert made.parents[0].id == 3
        assert 2 not in {p.id for p in made.parents}


def test_now_and_then_a_family_combines_with_the_best_of_the_others(toy_problem: Problem) -> None:
    history = [BASELINE, candidate(2, 50.0, branch=0), candidate(3, 20.0, branch=1)]
    visit = plan(toy_problem, history, TWO, index=7)  # fourth generation of family 1
    assert visit.kind == "combine"
    assert [p.id for p in visit.parents] == [3, 2]


def test_a_stalled_family_starts_again_from_the_baseline(toy_problem: Problem) -> None:
    history = [BASELINE, candidate(2, 50.0), candidate(3, 40.0), candidate(4, None), candidate(5, 30.0)]
    fresh = plan(toy_problem, history, ONE)
    assert (fresh.kind, fresh.branch) == ("rethink", 1)
    assert [p.id for p in fresh.parents] == [1]


def test_a_fresh_start_competes_only_with_itself(toy_problem: Problem) -> None:
    old = [candidate(2, 50.0), candidate(3, 40.0), candidate(4, None), candidate(5, 30.0)]
    history = [
        BASELINE,
        *old,
        candidate(6, 15.0, "rethink", branch=1),
        candidate(7, 17.0, "refine", branch=1),
    ]
    for index in range(8):
        made = plan(toy_problem, history, ONE, index)
        assert made.branch == 1
        assert made.parents[0].id == 7
        assert {p.id for p in made.parents} <= {6, 7}


def test_after_a_fresh_start_stalls_both_designs_are_combined(toy_problem: Problem) -> None:
    old = [candidate(2, 50.0), candidate(3, 40.0), candidate(4, None), candidate(5, 30.0)]
    new = [candidate(6 + i, 17.0 - i, "refine", branch=1) for i in range(4)]
    both = plan(toy_problem, [BASELINE, *old, *new], ONE)
    assert (both.kind, both.branch) == ("combine", 2)
    assert both.parents[0].id == 2
    assert {p.id for p in both.parents[1:]} <= {6, 7, 8}


def test_a_branch_where_nothing_was_valid_also_ends(toy_problem: Problem) -> None:
    history = [BASELINE, *(candidate(2 + i, None) for i in range(3))]
    assert plan(toy_problem, history, ONE).kind == "rethink"


def test_kinds_that_work_are_drawn_more_often(toy_problem: Problem) -> None:
    history = [BASELINE]
    for i in range(20):
        kind = "explore" if i % 2 else "simplify"
        history.append(candidate(2 + i, 10.0 + i if kind == "explore" else 1.0, kind))
    weights = kind_weights(toy_problem, history)
    assert weights["explore"] > 0.7
    assert weights["simplify"] < 0.2
    assert weights["refine"] == pytest.approx(1 / 3)
    never = [BASELINE, candidate(2, 99.0), *(candidate(3 + i, 1.0, "simplify") for i in range(60))]
    assert kind_weights(toy_problem, never)["simplify"] == MIN_WEIGHT


def test_target_is_far_from_the_best(toy_problem: Problem) -> None:
    assert target_score(toy_problem, []) is None
    assert target_score(toy_problem, [BASELINE]) == pytest.approx(10.5)
    history = [BASELINE, candidate(2, 20.0)]
    assert target_score(toy_problem, history) == pytest.approx(25.0)
    assert target_score(replace(toy_problem, best_possible=22.0), history) == pytest.approx(21.0)
    down = [candidate(1, 20.0), candidate(2, 10.0)]
    assert target_score(replace(toy_problem, direction="minimize"), down) == pytest.approx(5.0)


def test_minimize_takes_the_lowest_as_the_main_parent(toy_problem: Problem) -> None:
    history = [candidate(1, 20.0, kind=""), candidate(2, 5.0), candidate(3, 8.0)]
    made = plan(replace(toy_problem, direction="minimize"), history, ONE)
    assert made.parents[0].id == 2


def test_record_notes_are_the_changes_that_worked(toy_problem: Problem) -> None:
    history = [BASELINE, candidate(2, 12.0), candidate(3, 11.0), candidate(4, 13.0)]
    assert record_notes(toy_problem, history) == ["note 2", "note 4"]


def test_the_prompt_of_a_fresh_start(toy_problem: Problem) -> None:
    problem = replace(toy_problem, max_code_kb=60.0)
    prompt = build_prompt(
        problem,
        [BASELINE],
        "rethink",
        {"submitted": 9, "valid": 8},
        target=25.0,
        best=20.0,
        avoid=["uses a table"],
    )
    assert "### Reference: candidate #1, dev score 10.0, 0.0 KB of at most 60 KB" in prompt
    assert "## Ideas of the current design (choose something else)\n\n- uses a table" in prompt
    assert "than the parents'" not in prompt
    assert "Aim for 25" in prompt


def test_a_whole_run_leaves_a_dead_end(toy_problem: Problem) -> None:
    """The agent can only polish up to 6, unless it is asked to start again."""

    def agent(prompt: str) -> str:
        values = [int(v) for v in re.findall(r"f\(3\) = (-?\d+)", prompt)]
        if "generation: rethink" in prompt:
            value = 100
        else:
            value = values[0] + 1 if values[0] >= 100 or values[0] < 6 else 6
        return f"```python\n# {random.random()}\ndef f(x):\n    return {value}\n```\nNOTE: {value}\n"

    alone = EvolveConfig(agent=["unused"], generations=30, families=1, patience=10_000)
    with_starts = replace(alone, patience=3)
    evolve(toy_problem, alone, agent=agent)
    assert Archive().top(toy_problem, 1)[0].score == 6
    evolve(toy_problem, with_starts, agent=agent)
    assert (Archive().top(toy_problem, 1)[0].score or 0) >= 100


def test_old_archives_get_the_new_columns(toy_problem: Problem) -> None:
    archive = Archive()
    path = archive.path
    archive.submit(toy_problem, toy_problem.baseline_code, None, "old", "old")
    archive.close()
    with sqlite3.connect(path) as db:
        db.execute("ALTER TABLE candidates DROP COLUMN kind")
        db.execute("ALTER TABLE candidates DROP COLUMN branch")
    db.close()
    (old,) = Archive().history(toy_problem)
    assert (old.kind, old.branch) == ("", 0)


def test_all_kinds_have_instructions() -> None:
    from evolab.evolve import MUTATIONS

    assert set(MUTATIONS) == {*KINDS, "rethink"}


def test_combining_parents_that_do_not_fit_together(toy_problem: Problem) -> None:
    big = replace(BASELINE, code="x = 1\n" * 500)  # 3 KB
    problem = replace(toy_problem, max_code_kb=4.0)
    stats = {"submitted": 2, "valid": 2}
    combined = build_prompt(problem, [big, big], "combine", stats)
    assert "over 4 KB is refused without a score, so aim at 3.6 KB" in combined
    assert "The parents have 6.0 KB together" in combined
    assert "together" not in build_prompt(problem, [big, big], "refine", stats).split("## This generation")[1]
    assert "refused without a score" not in build_prompt(toy_problem, [big, big], "combine", stats)
