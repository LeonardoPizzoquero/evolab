"""Autonomous evolution loop: an external coding agent is the mutator.

The agent is any command that reads a prompt on stdin and prints its reply on
stdout (for example ``claude -p``). Each generation, evolab picks parents from
the archive (see `evolab.search`), asks the agent for a new candidate, evaluates
it on the dev split and stores it with its lineage. The holdout split is never touched here: a
human validates the winners afterwards with ``evolab validate``.
"""

from __future__ import annotations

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
from evolab.search import COMBINE, RETHINK, Plan, SearchConfig, plan_generation, record_notes

AGENT_PRESETS: dict[str, list[str]] = {
    # Headless Claude Code with every tool disabled: it only reads the prompt and answers.
    "claude": ["claude", "-p", "--tools", "", "--no-session-persistence"],
}

MUTATIONS: dict[str, str] = {
    "refine": "Make one focused improvement to the best parent. Use its feedback to pick the error "
    "category worth attacking, and change as little else as possible.",
    "explore": "Try an idea the parents do not use yet (a different signal, data structure, "
    "representation or decision rule). Keep what already works; the new idea must be the change.",
    "combine": "Combine the strongest ideas of the parents into a single candidate that should beat "
    "each of them.",
    "simplify": "Make the best parent simpler or faster without lowering its score: remove rules that do "
    "not pay for themselves, merge duplicated logic, tighten loops.",
    "rethink": "The search is stuck around one design. Start over from the reference candidate below with "
    "a different core idea, the one you believe has the highest ceiling, even if a first version "
    "scores less than the best so far. Write it as a base that others can improve: clear parts, "
    "no fine tuning.",
}

MAX_FEEDBACK_CHARS = 1500
MAX_FAILURE_CHARS = 300
SIZE_MARGIN = 0.9  # share of the size limit that agents are asked to use; they cannot count bytes exactly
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
    families: int = 3
    patience: int = 5


@dataclass
class Generation:
    index: int
    mutation: str
    parent_ids: list[int]
    branch: int = 0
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


def _describe(candidate: Candidate, label: str, problem: Problem) -> str:
    size = f"{len(candidate.code.encode()) / 1000:.1f} KB"
    limit = f" of at most {problem.max_code_kb:g} KB" if problem.max_code_kb else ""
    return (
        f"### {label}: candidate #{candidate.id}, dev score {candidate.score}, {size}{limit}\n"
        f"Note: {candidate.note or '-'}\n\n"
        f"Feedback:\n```\n{_clip(candidate.feedback, MAX_FEEDBACK_CHARS)}\n```\n\n"
        f"Code:\n```{problem.language}\n{candidate.code.rstrip()}\n```\n"
    )


def _size_task(problem: Problem, parents: Sequence[Candidate], mutation: str) -> str:
    """What to do about the size limit. Without it, most combined candidates go over the limit."""
    limit = problem.max_code_kb
    if not limit:
        return ""
    text = (
        f" A candidate over {limit:g} KB is refused without a score, so aim at {limit * SIZE_MARGIN:.3g} KB: "
        "when you add something, remove what pays least."
    )
    total = sum(len(p.code.encode()) for p in parents) / 1000
    if mutation == COMBINE and total > limit:
        text += (
            f" The parents have {total:.1f} KB together and cannot be merged whole: start from the best one "
            "and bring over the one idea of the others that is worth most."
        )
    return text


def build_prompt(
    problem: Problem,
    parents: Sequence[Candidate],
    mutation: str,
    stats: dict[str, int],
    failures: Sequence[Candidate] = (),
    *,
    focus: str = "",
    target: float | None = None,
    best: float | None = None,
    avoid: Sequence[str] = (),
) -> str:
    """The full instruction sent to the agent for one generation."""
    first = "Reference" if mutation == RETHINK else "Best"
    goal = "higher" if problem.direction == "maximize" else "lower"
    parts = [
        f"You are the mutation operator of an evolutionary search on the problem `{problem.name}`. "
        "Write ONE new candidate program"
        + ("." if mutation == RETHINK else f" whose dev score is {goal} than the parents'."),
        f"## Problem statement\n\n{problem.statement.strip()}",
        *(
            f"## Reference: `{name}`\n\n```{problem.language}\n{text.rstrip()}\n```"
            for name, text in problem.context.items()
        ),
        f"## Archive\n\n{stats['submitted']} candidates submitted, {stats['valid']} valid.",
        "## Parents\n\n"
        + "\n".join(
            _describe(p, first if i == 0 else f"Parent {i + 1}", problem) for i, p in enumerate(parents)
        ),
    ]
    if failures:
        lines = [f"- #{f.id}: {_clip(f.feedback, MAX_FAILURE_CHARS)}" for f in failures]
        parts.append("## Recent invalid candidates (avoid these mistakes)\n\n" + "\n".join(lines))
    if avoid:
        ideas = "\n".join(f"- {_clip(note, MAX_FAILURE_CHARS)}" for note in avoid)
        parts.append(f"## Ideas of the current design (choose something else)\n\n{ideas}")
    if focus:
        parts.append(f"## Focus of this run\n\n{focus.strip()}")
    task = MUTATIONS[mutation]
    if target is not None:
        task += f" The best score so far in the whole search is {best:.6g}. "
        task += f"Aim for {target:.6g}: that takes a new idea, not an adjustment."
    task += _size_task(problem, parents, mutation)
    parts.append(f"## This generation: {mutation}\n\n{task}")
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
    *,
    plan: Plan,
    agent: AgentFn,
) -> Generation:
    started = time.monotonic()
    archive = Archive(archive_path)  # one SQLite connection per thread
    parents = plan.parents
    gen = Generation(index, plan.kind, [p.id for p in parents], plan.branch)
    try:
        leader = archive.top(problem, 1)
        prompt = build_prompt(
            problem,
            parents,
            plan.kind,
            archive.stats(problem),
            archive.recent_failures(problem, 3),
            focus=config.focus,
            target=plan.target,
            best=leader[0].score if leader else None,
            avoid=record_notes(problem, archive.history(problem)) if plan.kind == RETHINK else (),
        )
        code, note = extract_candidate(agent(prompt))
        candidate, cached = archive.submit(
            problem,
            code,
            parents[0].id if parents else None,
            config.author,
            f"[{plan.kind}] {note}",
            kind=plan.kind,
            branch=plan.branch,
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
    search = SearchConfig(config.families, config.patience, config.parents)

    def next_plan(index: int) -> Plan:
        archive = Archive(path)
        try:
            return plan_generation(problem, archive.history(problem), search, index, config.seed)
        finally:
            archive.close()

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
                plan = next_plan(next_index)
                running.add(
                    pool.submit(
                        _one_generation, problem, path, config, next_index, plan=plan, agent=call_agent
                    )
                )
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
