"""What each generation of `evolve` works on: which family, which parents, which kind of change.

With a single population every candidate descends from the current best one, so a run keeps
polishing its first good idea. Two things work against that:

* **Families.** The population is split into families that do not see each other. Only now and
  then one of them receives the best candidate of the others, to combine.
* **Fresh starts.** A family without a new best for a while closes its branch. The next one
  starts again from the baseline and is asked for a different design. It competes only with
  itself until it stalls too, because a new idea starts worse than a polished one. After
  that, the family goes back to the best candidate and combines both.

The kind of change is drawn by how often each one produced a new best in this run.

Everything is derived from the archive, so a run can stop and continue.
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass

from evolab.archive import Candidate
from evolab.problem import Problem

REFINE, EXPLORE, COMBINE, SIMPLIFY, RETHINK = "refine", "explore", "combine", "simplify", "rethink"
KINDS = (REFINE, EXPLORE, COMBINE, SIMPLIFY)
AMBITIOUS = frozenset({EXPLORE, COMBINE, RETHINK})

VISIT_EVERY = 4  # a family receives the best of the others once in this many of its generations
PRIOR_BESTS, PRIOR_TRIES = 1.0, 3.0  # every kind starts as if it had one new best in three tries
MIN_WEIGHT = 0.08  # no kind disappears
TARGET_STEP = 0.5  # aim at this share of what the run has gained so far, on top of the best
FIRST_STEP = 0.05  # before any gain: this share of the score


@dataclass(frozen=True)
class SearchConfig:
    families: int = 3
    patience: int = 5  # generations of a family without a new best before a fresh start
    parents: int = 3


@dataclass(frozen=True)
class Plan:
    """One generation: `branch` is stored with the candidate, and `parents[0]` is the main parent."""

    kind: str
    branch: int
    parents: tuple[Candidate, ...]
    target: float | None = None


def _best(problem: Problem, candidates: Sequence[Candidate]) -> Candidate | None:
    best: Candidate | None = None
    for c in candidates:
        if not c.valid or c.score is None:
            continue
        if best is None or best.score is None or problem.better(c.score, best.score):
            best = c
    return best


def _stalled(problem: Problem, members: Sequence[Candidate]) -> int:
    """How many candidates came after the best one of the branch."""
    best = _best(problem, members)
    return sum(c.id > best.id for c in members) if best else len(members)


def record_notes(problem: Problem, history: Sequence[Candidate], limit: int = 10) -> list[str]:
    """What the latest bests of the whole search changed, so that a fresh start can avoid it."""
    notes: list[str] = []
    top: float | None = None
    for c in history:
        if c.valid and c.score is not None and (top is None or problem.better(c.score, top)):
            top = c.score
            if c.kind and c.note:
                notes.append(c.note)
    return notes[-limit:]


def kind_weights(problem: Problem, history: Sequence[Candidate]) -> dict[str, float]:
    """Share of the tries of each kind that gave its branch a new best, from a mild prior."""
    bests = dict.fromkeys(KINDS, PRIOR_BESTS)
    tries = dict.fromkeys(KINDS, PRIOR_TRIES)
    top: dict[int, float] = {}
    for c in history:
        improved = c.valid and c.score is not None
        if improved and c.score is not None and c.branch in top:
            improved = problem.better(c.score, top[c.branch])
        if improved and c.score is not None:
            top[c.branch] = c.score
        if c.kind in tries:
            tries[c.kind] += 1
            bests[c.kind] += improved
    return {kind: max(MIN_WEIGHT, bests[kind] / tries[kind]) for kind in KINDS}


def target_score(problem: Problem, history: Sequence[Candidate]) -> float | None:
    """A score that small adjustments will not reach."""
    best = _best(problem, history)
    first = next((c.score for c in history if c.valid and c.score is not None), None)
    if best is None or best.score is None or first is None:
        return None
    step = TARGET_STEP * abs(best.score - first) or FIRST_STEP * abs(best.score)
    if problem.best_possible is not None:
        step = min(step, TARGET_STEP * abs(problem.best_possible - best.score))
    return best.score + step if problem.direction == "maximize" else best.score - step


def _company(
    main: Candidate, pool: Sequence[Candidate], wanted: int, rng: random.Random
) -> tuple[Candidate, ...]:
    """The main parent and random others, half of the time among the ten best of the pool."""
    chosen = [main]
    left = [c for c in pool if c.id != main.id]
    while left and len(chosen) < wanted:
        pick = rng.choice(left[:10] if rng.random() < 0.5 else left)
        left.remove(pick)
        chosen.append(pick)
    return tuple(chosen)


def plan_generation(
    problem: Problem, history: Sequence[Candidate], config: SearchConfig, index: int, seed: int
) -> Plan:
    """Decide generation `index` from every candidate so far, oldest first."""
    rng = random.Random(seed * 1_000_003 + index)
    families = max(1, config.families)
    family = index % families
    valid = [c for c in history if c.valid and c.score is not None]
    if not valid:
        return Plan(EXPLORE, family, ())
    ranked = sorted(
        valid, key=lambda c: (-(c.score or 0) if problem.direction == "maximize" else c.score, c.id)
    )
    seed_candidate, best = valid[0], ranked[0]
    own = [c for c in history if c.kind and c.branch % families == family]
    branch = max((c.branch for c in own), default=family)
    if _stalled(problem, [c for c in own if c.branch == branch]) >= config.patience:
        branch += families
    fresh = (branch // families) % 2 == 1  # branches alternate: polish, fresh start, polish both, ...
    target = target_score(problem, history)
    members = [c for c in ranked if c.kind and c.branch == branch]

    if not members and fresh:
        return Plan(RETHINK, branch, (seed_candidate,), target)
    if not members:
        before = [c for c in ranked if c.kind and c.branch == branch - families]
        start = best if branch >= families else seed_candidate
        kind = COMBINE if before and before[0].id != start.id else EXPLORE
        return Plan(kind, branch, _company(start, before[:3], config.parents, rng), target)

    others = [c for c in ranked if c.branch % families != family and c.kind]
    if others and not fresh and (index // families) % VISIT_EVERY == VISIT_EVERY - 1:
        return Plan(COMBINE, branch, (members[0], others[0]), target)
    weights = kind_weights(problem, history)
    kinds = [k for k in KINDS if k != COMBINE or len(members) > 1]
    kind = rng.choices(kinds, [weights[k] for k in kinds])[0]
    return Plan(
        kind,
        branch,
        _company(members[0], members, config.parents, rng),
        target if kind in AMBITIOUS else None,
    )
