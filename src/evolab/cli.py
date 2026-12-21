"""Command-line interface. Every command accepts --json for machine-readable output."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from evolab.archive import Archive
from evolab.evolve import EvolveConfig, Generation, evolve, resolve_agent
from evolab.problem import find_problem, list_problems
from evolab.runner import evaluate

Handler = Callable[[argparse.Namespace], int]


def _emit(args: argparse.Namespace, data: Any, text: str) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False) if args.json else text)


def _read_code(path: str) -> str:
    return sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")


def cmd_problems(args: argparse.Namespace) -> int:
    problems = list_problems()
    data = [
        {"name": p.name, "title": p.title, "direction": p.direction, "summary": p.summary} for p in problems
    ]
    text = "\n".join(f"{p.name:<24} {p.title}  ({p.direction})" for p in problems)
    _emit(args, data, text)
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    problem = find_problem(args.problem)
    data = {"name": problem.name, "statement": problem.statement, "baseline": problem.baseline_code}
    _emit(args, data, problem.statement)
    return 0


def cmd_eval(args: argparse.Namespace) -> int:
    result = evaluate(find_problem(args.problem), _read_code(args.file), args.split)
    _emit(args, result.to_dict(), f"valid={result.valid} score={result.score}\n{result.feedback}")
    return 0 if result.valid else 1


def cmd_submit(args: argparse.Namespace) -> int:
    problem = find_problem(args.problem)
    archive = Archive()
    candidate, cached = archive.submit(problem, _read_code(args.file), args.parent, args.author, args.note)
    best = archive.top(problem, 1)
    is_best = bool(best and best[0].id == candidate.id)
    data = {
        **candidate.summary(),
        "feedback": candidate.feedback,
        "metrics": candidate.metrics,
        "cached": cached,
        "is_best": is_best,
    }
    flags = (" (already in archive)" if cached else "") + ("  NEW BEST" if is_best else "")
    _emit(
        args,
        data,
        f"#{candidate.id} valid={candidate.valid} score={candidate.score}{flags}\n{candidate.feedback}",
    )
    return 0 if candidate.valid else 1


def cmd_top(args: argparse.Namespace) -> int:
    problem = find_problem(args.problem)
    archive = Archive()
    candidates = archive.top(problem, args.n)
    rows = [f"{'id':>5} {'score':>10} {'holdout':>10}  author / note"]
    for c in candidates:
        holdout = f"{c.holdout:.4f}" if c.holdout is not None else "-"
        rows.append(f"{c.id:>5} {c.score or 0:>10.4f} {holdout:>10}  {c.author} / {c.note}")
    _emit(args, {"stats": archive.stats(problem), "top": [c.summary() for c in candidates]}, "\n".join(rows))
    return 0


def cmd_get(args: argparse.Namespace) -> int:
    c = Archive().get(args.id)
    _emit(args, {**c.summary(), "code": c.code, "metrics": c.metrics, "feedback": c.feedback}, c.code)
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    archive = Archive()
    problem = find_problem(archive.get(args.id).problem)
    result = archive.validate_holdout(problem, args.id)
    _emit(args, result.to_dict(), f"holdout: valid={result.valid} score={result.score}\n{result.feedback}")
    return 0 if result.valid else 1


def cmd_evolve(args: argparse.Namespace) -> int:
    problem = find_problem(args.problem)
    agent = resolve_agent(args.agent)
    if args.model:
        agent += ["--model", args.model]
    config = EvolveConfig(
        agent=agent,
        generations=args.generations,
        parents=args.parents,
        workers=args.workers,
        agent_timeout_s=args.agent_timeout,
        max_minutes=args.max_minutes,
        seed=args.seed,
        author=args.author,
        focus=args.focus,
    )

    def report(gen: Generation) -> None:
        if args.json:
            print(json.dumps(gen.to_dict(), ensure_ascii=False), flush=True)
            return
        if gen.error:
            outcome = f"agent error: {gen.error}"
        else:
            outcome = f"#{gen.candidate_id} valid={gen.valid} score={gen.score}"
            outcome += " (duplicate)" if gen.cached else ""
            outcome += "  NEW BEST" if gen.is_best else ""
        print(f"gen {gen.index:>4} [{gen.mutation:<8}] {outcome}  {gen.seconds:.0f}s  {gen.note}", flush=True)

    generations = evolve(problem, config, on_generation=report)
    archive = Archive()
    best = archive.top(problem, 1)
    archive.close()
    new_bests = [g.candidate_id for g in generations if g.is_best]
    valid = sum(g.valid for g in generations)
    errors = sum(bool(g.error) for g in generations)
    if args.json:
        summary = {
            "generations": len(generations),
            "valid": valid,
            "new_bests": new_bests,
            "agent_errors": errors,
            "best": best[0].summary() if best else None,
        }
        print(json.dumps({"summary": summary}, ensure_ascii=False))
    else:
        top = f"#{best[0].id} score={best[0].score}" if best else "-"
        print(
            f"done: {len(generations)} generations, {valid} valid, {len(new_bests)} new bests, "
            f"{errors} agent errors; best {top} (validate it with: evolab validate <id>)"
        )
    return 0


def cmd_mcp(args: argparse.Namespace) -> int:
    from evolab.mcp_server import run  # noqa: PLC0415 - mcp is an optional dependency

    run()
    return 0


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="machine-readable output")
    parser = argparse.ArgumentParser(prog="evolab", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    def command(name: str, handler: Handler, help_text: str) -> argparse.ArgumentParser:
        p = sub.add_parser(name, parents=[common], help=help_text)
        p.set_defaults(handler=handler)
        return p

    command("problems", cmd_problems, "list problems")
    command("show", cmd_show, "print a problem statement").add_argument("problem")

    p = command("eval", cmd_eval, "evaluate a file without saving it")
    p.add_argument("problem")
    p.add_argument("file", help="candidate .py file, or - for stdin")
    p.add_argument("--split", default="dev", choices=["dev", "holdout"])

    p = command("submit", cmd_submit, "evaluate on dev and store in the archive")
    p.add_argument("problem")
    p.add_argument("file", help="candidate .py file, or - for stdin")
    p.add_argument("--parent", type=int, default=None)
    p.add_argument("--author", default="human")
    p.add_argument("--note", default="")

    p = command("top", cmd_top, "leaderboard")
    p.add_argument("problem")
    p.add_argument("-n", type=int, default=10)

    command("get", cmd_get, "print a candidate's code").add_argument("id", type=int)
    validate = command("validate", cmd_validate, "score a stored candidate on the hidden holdout split")
    validate.add_argument("id", type=int)
    p = command("evolve", cmd_evolve, "run the loop autonomously, with a coding agent as the mutator")
    p.add_argument("problem")
    p.add_argument(
        "--agent",
        default="claude",
        help="preset name (claude) or a command that reads the prompt on stdin and prints the reply",
    )
    p.add_argument("--model", default=None, help="appended as --model to the agent command (e.g. sonnet)")
    p.add_argument("-g", "--generations", type=int, default=10)
    p.add_argument("--parents", type=int, default=3)
    p.add_argument("--workers", type=int, default=1, help="generations run in parallel")
    p.add_argument("--agent-timeout", type=float, default=900.0, help="seconds per agent call")
    p.add_argument("--max-minutes", type=float, default=None, help="stop starting generations after this")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--author", default="evolve")
    p.add_argument(
        "--focus",
        default="",
        help='what this run should aim for, added to every prompt (e.g. "cut false merges")',
    )
    command("mcp", cmd_mcp, "run the MCP server over stdio")
    return parser


def _tolerate_unencodable_output() -> None:
    """Never crash on a character the console cannot show, such as "→" on a cp1252 Windows
    console: notes and feedback come from agents and can contain anything."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(errors="backslashreplace")


def main(argv: Sequence[str] | None = None) -> int:
    _tolerate_unencodable_output()
    args = build_parser().parse_args(argv)
    handler: Handler = args.handler
    try:
        return handler(args)
    except KeyError as exc:
        print(f"error: {exc.args[0]}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
