"""Did the gain of a run survive data it never saw?

A run keeps whatever scores best on dev, so its dev gain is always flattering. The audit scores
every version that was once the best (the chain of new bests) on the hidden holdout and compares
the two gains.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from evolab.archive import Archive, Candidate
from evolab.problem import Problem

ENOUGH = 0.95  # share of the holdout gain after which the later new bests added little

RISES, SAME, FALLS, FAILS = "rises", "same", "falls", "fails"


@dataclass(frozen=True)
class Step:
    """One new best, with what the holdout says about it compared with the best before it."""

    id: int
    dev: float
    holdout: float | None  # None when the version breaks on the holdout
    size: int
    verdict: str  # empty for the version the run started from


@dataclass(frozen=True)
class Audit:
    steps: list[Step]

    @property
    def kept(self) -> float | None:
        """Holdout gain divided by dev gain, first version to last."""
        first, last = self.steps[0], self.steps[-1]
        if first.holdout is None or last.holdout is None or first.dev == last.dev:
            return None
        return (last.holdout - first.holdout) / (last.dev - first.dev)

    @property
    def early_enough(self) -> Step | None:
        """The first version that already had nearly all of the holdout gain, if it is not the last."""
        first, last = self.steps[0], self.steps[-1]
        if self.kept is None or self.kept <= 0 or first.holdout is None or last.holdout is None:
            return None
        gain = last.holdout - first.holdout
        for step in self.steps[1:-1]:
            if step.holdout is not None and (step.holdout - first.holdout) / gain >= ENOUGH:
                return step
        return None

    def count(self, verdict: str) -> int:
        return sum(step.verdict == verdict for step in self.steps)

    def to_dict(self) -> dict[str, Any]:
        early = self.early_enough
        return {
            "steps": [vars(step) for step in self.steps],
            "kept": self.kept,
            "rises": self.count(RISES),
            "same": self.count(SAME),
            "falls": self.count(FALLS),
            "fails": self.count(FAILS),
            "early_enough": early.id if early else None,
        }


def new_bests(problem: Problem, candidates: Sequence[Candidate]) -> list[Candidate]:
    """The candidates that were the best on dev when they arrived, in order."""
    chain: list[Candidate] = []
    best: float | None = None
    for candidate in candidates:
        if not candidate.valid or candidate.score is None:
            continue
        if best is None or problem.better(candidate.score, best):
            best = candidate.score
            chain.append(candidate)
    return chain


def _verdict(problem: Problem, before: float | None, after: float | None) -> str:
    if after is None:
        return FAILS
    if before is None or problem.better(after, before):
        return RISES
    return SAME if after == before else FALLS


def audit(problem: Problem, archive: Archive, on_step: Callable[[int, int], None] | None = None) -> Audit:
    """Score the chain of new bests on the holdout. Scores already in the archive are reused."""
    chain = new_bests(problem, archive.history(problem))
    if not chain:
        raise KeyError(f"no valid candidate of {problem.name} in the archive")
    steps: list[Step] = []
    for index, candidate in enumerate(chain):
        if on_step:
            on_step(index + 1, len(chain))
        holdout = candidate.holdout
        if holdout is None:
            result = archive.validate_holdout(problem, candidate.id)
            holdout = result.score if result.valid else None
        verdict = _verdict(problem, steps[-1].holdout, holdout) if steps else ""
        size = len(candidate.code.encode())
        assert candidate.score is not None
        steps.append(Step(candidate.id, candidate.score, holdout, size, verdict))
    return Audit(steps)
