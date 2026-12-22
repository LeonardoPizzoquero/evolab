"""Autonomous evolution loop: an external coding agent is the mutator.

The agent is any command that reads a prompt on stdin and prints its reply on
stdout (for example ``claude -p``). Each generation, evolab samples parents from
the archive, asks the agent for a new candidate, evaluates it on the dev split
and stores it with its lineage. The holdout split is never touched here: a
human validates the winners afterwards with ``evolab validate``.
"""

from __future__ import annotations

import random
import re
import shlex
import shutil
import subprocess
import time
from collections.abc import Callable, Sequence
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from evolab.archive import Archive, Candidate
from evolab.problem import Problem

AGENT_PRESETS: dict[str, list[str]] = {
    # Headless Claude Code with every tool disabled: it only reads the prompt and answers.
    "claude": ["claude", "-p", "--tools", "", "--no-session-persistence"],
}

MUTATIONS: tuple[tuple[str, str], ...] = (
    (
        "refine",
        "Make one focused improvement to the best parent. Use its feedback to pick the error "
        "category worth attacking, and change as little else as possible.",
    ),
    (
        "explore",
        "Try an idea the parents do not use yet (a different signal, blocking strategy, "
        "data structure or decision rule). Keep what already works; the new idea must be the change.",
    ),
    (
        "combine",
        "Combine the strongest ideas of the parents into a single candidate that should beat each of them.",
    ),
    (
        "simplify",
        "Make the best parent simpler or faster without lowering its score: remove rules that do not "
        "pay for themselves, merge duplicated logic, tighten loops.",
    ),
)

MAX_FEEDBACK_CHARS = 1500
MAX_FAILURE_CHARS = 300
CODE_BLOCK = re.compile(r"```[a-z+]*[ \t]*\r?\n(.*?)```", re.DOTALL)
NOTE_LINE = re.compile(r"^NOTE:\s*(.+)$", re.MULTILINE)


class AgentError(RuntimeError):
    """The agent command failed, timed out or replied without a candidate."""


@dataclass(frozen=True)
class EvolveConfig:
    agent: Sequence[str]
    generations: int = 10
    parents: int = 3
    workers: int = 1
    agent_timeout_s: float = 900.0
    max_minutes: float | None = None
    seed: int = 0
    author: str = "evolve"
    focus: str = ""


@dataclass
class Generation:
    index: int
    mutation: str
    parent_ids: list[int]
    candidate_id: int | None = None
    valid: bool = False
    score: float | None = None
    cached: bool = False
    is_best: bool = False
    note: str = ""
    error: str = ""
    seconds: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def resolve_agent(spec: str | Sequence[str]) -> list[str]:
    """Turn a preset name or a command line into an argument list."""
    if isinstance(spec, str):
        if spec in AGENT_PRESETS:
            return list(AGENT_PRESETS[spec])
        return shlex.split(spec)
    return list(spec)


def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit] + "\n[... truncated]"


def _describe(candidate: Candidate, label: str, language: str) -> str:
    return (
        f"### {label}: candidate #{candidate.id}, dev score {candidate.score}\n"
        f"Note: {candidate.note or '-'}\n\n"
        f"Feedback:\n```\n{_clip(candidate.feedback, MAX_FEEDBACK_CHARS)}\n```\n\n"
        f"Code:\n```{language}\n{candidate.code.rstrip()}\n```\n"
    )


def build_prompt(
    problem: Problem,
    parents: Sequence[Candidate],
    mutation: tuple[str, str],
    stats: dict[str, int],
    failures: Sequence[Candidate] = (),
    *,
    focus: str = "",
) -> str:
    """The full instruction sent to the agent for one generation."""
    goal = "higher" if problem.direction == "maximize" else "lower"
    parts = [
        f"You are the mutation operator of an evolutionary search on the problem `{problem.name}`. "
        f"Write ONE new candidate program whose dev score is {goal} than the parents'.",
        f"## Problem statement\n\n{problem.statement.strip()}",
        *(
            f"## Reference: `{name}`\n\n```{problem.language}\n{text.rstrip()}\n```"
            for name, text in problem.context.items()
        ),
        f"## Archive\n\n{stats['submitted']} candidates submitted, {stats['valid']} valid.",
        "## Parents\n\n"
        + "\n".join(
            _describe(p, "Best" if i == 0 else f"Parent {i + 1}", problem.language)
            for i, p in enumerate(parents)
        ),
    ]
    if failures:
        lines = [f"- #{f.id}: {_clip(f.feedback, MAX_FAILURE_CHARS)}" for f in failures]
        parts.append("## Recent invalid candidates (avoid these mistakes)\n\n" + "\n".join(lines))
    if focus:
        parts.append(f"## Focus of this run\n\n{focus.strip()}")
    name, instruction = mutation
    parts.append(f"## This generation: {name}\n\n{instruction}")
    parts.append(
        "## Answer format\n\n"
        f"Reply with the complete candidate file in a single ```{problem.language} code block, followed by "
        "one line `NOTE: <what you changed, under 100 characters>`. Do not use tools; do not explain further."
    )
    return "\n\n".join(parts) + "\n"


def extract_candidate(reply: str) -> tuple[str, str]:
    """Return (code, note) from the agent's reply. The last code block wins."""
    blocks = CODE_BLOCK.findall(reply)
    if not blocks:
        raise AgentError("reply has no code block")
    code = blocks[-1].strip() + "\n"
    notes = NOTE_LINE.findall(reply)
    note = notes[-1].strip()[:200] if notes else ""
    return code, note


def run_agent(command: Sequence[str], prompt: str, timeout_s: float) -> str:
    """Send `prompt` on stdin to the agent command and return its stdout."""
    if not command:
        raise AgentError("empty agent command")
    executable = shutil.which(command[0]) or command[0]
    try:
        proc = subprocess.run(
            [executable, *command[1:]],
            input=prompt,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
            check=False,
        )
    except FileNotFoundError as exc:
        raise AgentError(f"agent command not found: {command[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise AgentError(f"agent exceeded {timeout_s:.0f}s") from exc
    if proc.returncode != 0:
        raise AgentError(f"agent exited with {proc.returncode}: {_clip(proc.stderr.strip(), 500)}")
    return proc.stdout


AgentFn = Callable[[str], str]
GenerationCallback = Callable[[Generation], None]


def _one_generation(
    problem: Problem,
    archive_path: Path,
    config: EvolveConfig,
    index: int,
    agent: AgentFn,
) -> Generation:
    started = time.monotonic()
    archive = Archive(archive_path)  # one SQLite connection per thread
    rng = random.Random(config.seed * 1_000_003 + index)
    mutation = MUTATIONS[index % len(MUTATIONS)]
    parents = archive.sample_parents(problem, config.parents, seed=rng.randrange(2**31))
    gen = Generation(index=index, mutation=mutation[0], parent_ids=[p.id for p in parents])
    try:
        prompt = build_prompt(
            problem,
            parents,
            mutation,
            archive.stats(problem),
            archive.recent_failures(problem, 3),
            focus=config.focus,
        )
        code, note = extract_candidate(agent(prompt))
        candidate, cached = archive.submit(
            problem, code, parents[0].id if parents else None, config.author, f"[{mutation[0]}] {note}"
        )
        gen.candidate_id = candidate.id
        gen.valid = candidate.valid
        gen.score = candidate.score
        gen.cached = cached
        gen.note = note
        best = archive.top(problem, 1)
        gen.is_best = bool(candidate.valid and not cached and best and best[0].id == candidate.id)
    except AgentError as exc:
        gen.error = str(exc)
    finally:
        archive.close()
    gen.seconds = round(time.monotonic() - started, 1)
    return gen


def evolve(
    problem: Problem,
    config: EvolveConfig,
    archive_path: Path | None = None,
    on_generation: GenerationCallback | None = None,
    agent: AgentFn | None = None,
) -> list[Generation]:
    """Run up to `config.generations` generations, `config.workers` at a time.

    `agent` overrides the command in `config.agent` (used by tests). The baseline
    is submitted first when the archive has no valid candidate for the problem.
    """
    seed_archive = Archive(archive_path)
    path = seed_archive.path
    if not seed_archive.top(problem, 1):
        seed_archive.submit(problem, problem.baseline_code, None, "baseline", "baseline")
    seed_archive.close()

    command = list(config.agent)

    def default_agent(prompt: str) -> str:
        return run_agent(command, prompt, config.agent_timeout_s)

    call_agent = agent or default_agent
    deadline = time.monotonic() + config.max_minutes * 60 if config.max_minutes else None
    results: list[Generation] = []
    next_index = 0
    with ThreadPoolExecutor(max_workers=max(1, config.workers)) as pool:
        running: set[Future[Generation]] = set()
        while next_index < config.generations or running:
            out_of_time = deadline is not None and time.monotonic() >= deadline
            while not out_of_time and next_index < config.generations and len(running) < config.workers:
                running.add(pool.submit(_one_generation, problem, path, config, next_index, call_agent))
                next_index += 1
            if not running:
                break
            done, running = wait(running, return_when=FIRST_COMPLETED)
            for future in done:
                gen = future.result()
                results.append(gen)
                if on_generation:
                    on_generation(gen)
    return sorted(results, key=lambda g: g.index)
