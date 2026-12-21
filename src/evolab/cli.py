"""Command-line interface. Every command accepts --json for machine-readable output."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from evolab.archive import Archive
from evolab.problem import find_problem, list_problems
from evolab.runner import evaluate


def _out(args, data, text: str) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False) if args.json else text)


def _read_code(path: str) -> str:
    return sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")


def cmd_problems(args) -> int:
    ps = list_problems()
    data = [{"name": p.name, "title": p.title, "direction": p.direction, "summary": p.summary} for p in ps]
    text = "\n".join(f"{p.name:<24} {p.title}  ({p.direction})" for p in ps)
    _out(args, data, text)
    return 0


def cmd_show(args) -> int:
    p = find_problem(args.problem)
    if args.json:
        _out(args, {"name": p.name, "statement": p.statement, "baseline": p.baseline_code}, "")
    else:
        print(p.statement)
    return 0


def cmd_eval(args) -> int:
    p = find_problem(args.problem)
    res = evaluate(p, _read_code(args.file), args.split)
    text = f"valid={res.valid} score={res.score}\n{res.feedback}"
    _out(args, res.to_dict(), text)
    return 0 if res.valid else 1


def cmd_submit(args) -> int:
    p = find_problem(args.problem)
    arch = Archive()
    cand, cached = arch.submit(p, _read_code(args.file), args.parent, args.author, args.note)
    best = arch.top(p, 1)
    data = {**cand.summary(), "feedback": cand.feedback, "metrics": cand.metrics,
            "cached": cached, "is_best": bool(best and best[0].id == cand.id)}
    text = (f"#{cand.id} valid={cand.valid} score={cand.score}"
            f"{' (already in archive)' if cached else ''}{'  NEW BEST' if data['is_best'] else ''}\n"
            f"{cand.feedback}")
    _out(args, data, text)
    return 0 if cand.valid else 1


def cmd_top(args) -> int:
    p = find_problem(args.problem)
    arch = Archive()
    cands = arch.top(p, args.n)
    data = {"stats": arch.stats(p), "top": [c.summary() for c in cands]}
    rows = [f"{'id':>5} {'score':>10} {'holdout':>10}  author / note"]
    for c in cands:
        ho = f"{c.holdout:.4f}" if c.holdout is not None else "-"
        rows.append(f"{c.id:>5} {c.score:>10.4f} {ho:>10}  {c.author} / {c.note}")
    _out(args, data, "\n".join(rows))
    return 0


def cmd_get(args) -> int:
    c = Archive().get(args.id)
    _out(args, {**c.summary(), "code": c.code, "metrics": c.metrics, "feedback": c.feedback}, c.code)
    return 0


def cmd_validate(args) -> int:
    arch = Archive()
    c = arch.get(args.id)
    p = find_problem(c.problem)
    res = arch.validate_holdout(p, args.id)
    _out(args, res.to_dict(), f"holdout: valid={res.valid} score={res.score}\n{res.feedback}")
    return 0 if res.valid else 1


def cmd_mcp(args) -> int:
    from evolab.mcp_server import run

    run()
    return 0


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="machine-readable output")
    ap = argparse.ArgumentParser(prog="evolab", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    _add = sub.add_parser

    def add_parser(name, **kw):
        return _add(name, parents=[common], **kw)

    sub.add_parser = add_parser

    sub.add_parser("problems", help="list problems").set_defaults(fn=cmd_problems)

    s = sub.add_parser("show", help="print a problem statement")
    s.add_argument("problem")
    s.set_defaults(fn=cmd_show)

    s = sub.add_parser("eval", help="evaluate a file without saving it")
    s.add_argument("problem")
    s.add_argument("file", help="candidate .py file, or - for stdin")
    s.add_argument("--split", default="dev", choices=["dev", "holdout"])
    s.set_defaults(fn=cmd_eval)

    s = sub.add_parser("submit", help="evaluate on dev and store in the archive")
    s.add_argument("problem")
    s.add_argument("file", help="candidate .py file, or - for stdin")
    s.add_argument("--parent", type=int, default=None)
    s.add_argument("--author", default="human")
    s.add_argument("--note", default="")
    s.set_defaults(fn=cmd_submit)

    s = sub.add_parser("top", help="leaderboard")
    s.add_argument("problem")
    s.add_argument("-n", type=int, default=10)
    s.set_defaults(fn=cmd_top)

    s = sub.add_parser("get", help="print a candidate's code")
    s.add_argument("id", type=int)
    s.set_defaults(fn=cmd_get)

    s = sub.add_parser("validate", help="score a stored candidate on the hidden holdout split")
    s.add_argument("id", type=int)
    s.set_defaults(fn=cmd_validate)

    sub.add_parser("mcp", help="run the MCP server (stdio)").set_defaults(fn=cmd_mcp)
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.fn(args)
    except KeyError as e:
        print(f"error: {e.args[0]}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
