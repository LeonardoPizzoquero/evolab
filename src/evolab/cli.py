"""Command-line interface. Every command accepts --json for machine-readable output."""

from __future__ import annotations

import argparse
import json
import sys
import time
import webbrowser
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from evolab.archive import Archive
from evolab.audit import ENOUGH, FAILS, FALLS, RISES, SAME, Audit, audit
from evolab.evolve import EvolveConfig, Generation, evolve, resolve_agent
from evolab.problem import Problem, find_problem, list_problems
from evolab.report import REFRESH_S, LiveStatus, report_data, write_report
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


def _audit_text(found: Audit) -> str:
    rows = [f"{'id':>5} {'dev':>12} {'holdout':>12} {'bytes':>8}  on the holdout"]
    for step in found.steps:
        holdout = "-" if step.holdout is None else f"{step.holdout:.4f}"
        rows.append(f"{step.id:>5} {step.dev:>12.4f} {holdout:>12} {step.size:>8}  {step.verdict or 'start'}")
    moves = len(found.steps) - 1
    if moves:
        counts = ", ".join(f"{found.count(v)} {v}" for v in (RISES, SAME, FALLS, FAILS) if found.count(v))
        rows += ["", f"{moves} new best(s) on dev; on the holdout: {counts}"]
    if found.kept is not None:
        rows.append(f"holdout gain / dev gain: {found.kept:.0%}")
    if early := found.early_enough:
        rows.append(
            f"#{early.id} already had {ENOUGH:.0%} of the holdout gain: the new bests after it added little"
        )
    rows.append("If you choose a version by its holdout score, this holdout is spent: confirm on new data.")
    return "\n".join(rows)


def cmd_audit(args: argparse.Namespace) -> int:
    problem = find_problem(args.problem)
    archive = Archive()

    def progress(done: int, total: int) -> None:
        print(f"holdout {done}/{total}", file=sys.stderr, flush=True)

    try:
        found = audit(problem, archive, on_step=progress)
    finally:
        archive.close()
    _emit(args, found.to_dict(), _audit_text(found))
    return 0


def _refresh_report(
    path: Path, problem: Problem, live: LiveStatus | None = None, watch: bool = False
) -> bool:
    """Rewrite the report from the archive. A failed write is a warning: it must not stop a run."""
    archive = Archive()
    try:
        write_report(path, problem, archive.history(problem), live, watch)
    except OSError as exc:
        print(f"warning: report not written: {exc}", file=sys.stderr)
        return False
    finally:
        archive.close()
    return True


def cmd_report(args: argparse.Namespace) -> int:
    problem = find_problem(args.problem)
    path = Path(args.output or f"{problem.name}-report.html").resolve()
    if path.suffix.lower() not in {".html", ".svg"}:
        print("error: the report file must end in .html or .svg", file=sys.stderr)
        return 2
    if not _refresh_report(path, problem, watch=args.watch):
        return 1
    archive = Archive()
    data = {**report_data(problem, archive.history(problem)), "file": str(path)}
    archive.close()
    _emit(args, data, f"report: {path}")
    if args.open:
        webbrowser.open(path.as_uri())
    try:
        while args.watch:
            time.sleep(REFRESH_S)
            _refresh_report(path, problem, watch=True)
    except KeyboardInterrupt:
        _refresh_report(path, problem)
    return 0


def cmd_evolve(args: argparse.Namespace) -> int:
    problem = find_problem(args.problem)
    report_path = Path(args.report).resolve() if args.report else None
    if report_path and report_path.suffix.lower() not in {".html", ".svg"}:
        print("error: the report file must end in .html or .svg", file=sys.stderr)
        return 2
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
        families=args.families,
        patience=args.patience,
    )

    done = 0

    def report(gen: Generation) -> None:
        nonlocal done
        done += 1
        if report_path:
            _refresh_report(report_path, problem, LiveStatus(done, config.generations))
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

    if report_path:
        _refresh_report(report_path, problem, LiveStatus(0, config.generations))
    try:
        generations = evolve(problem, config, on_generation=report)
    finally:
        if report_path:
            _refresh_report(report_path, problem)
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
    p.add_argument("file", help="candidate file, or - for stdin")
    p.add_argument("--split", default="dev", choices=["dev", "holdout"])

    p = command("submit", cmd_submit, "evaluate on dev and store in the archive")
    p.add_argument("problem")
    p.add_argument("file", help="candidate file, or - for stdin")
    p.add_argument("--parent", type=int, default=None)
    p.add_argument("--author", default="human")
    p.add_argument("--note", default="")

    p = command("top", cmd_top, "leaderboard")
    p.add_argument("problem")
    p.add_argument("-n", type=int, default=10)

    command("get", cmd_get, "print a candidate's code").add_argument("id", type=int)
    validate = command("validate", cmd_validate, "score a stored candidate on the hidden holdout split")
    validate.add_argument("id", type=int)
    command(
        "audit", cmd_audit, "score every new best of a run on the holdout: how much of the gain is real?"
    ).add_argument("problem")
    p = command("evolve", cmd_evolve, "run the loop autonomously, with a coding agent as the mutator")
    p.add_argument("problem")
    p.add_argument(
        "--agent",
        default="claude",
        help="preset name (claude) or a command that reads the prompt on stdin and prints the reply",
    )
    p.add_argument(
        "--families",
        type=int,
        default=3,
        help="groups that evolve apart and rarely share their best (default: 3)",
    )
    p.add_argument(
        "--patience",
        type=int,
        default=5,
        help="generations of a family without a new best before it starts again (default: 5)",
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
    p.add_argument(
        "--report", metavar="FILE", help="keep an .html (or .svg) report up to date during the run"
    )

    p = command(
        "report", cmd_report, "draw a run: every candidate, the new bests and how the best came to be"
    )
    p.add_argument("problem")
    p.add_argument("-o", "--output", help="an .html page or an .svg chart (default: <problem>-report.html)")
    p.add_argument(
        "--watch", action="store_true", help="keep updating it until Ctrl+C, for a run in progress"
    )
    p.add_argument("--open", action="store_true", help="open it in the browser")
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
