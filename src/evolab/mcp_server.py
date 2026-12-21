"""MCP server: lets any MCP-capable agent act as the mutator of the evolution loop.

The agent reads a problem, samples parents, writes an improved candidate and
submits it. The holdout split is deliberately NOT exposed here: agents optimize
on dev only, and a human runs `evolab validate` before trusting a result.
"""

from __future__ import annotations

try:  # MCP Python SDK v2
    from mcp.server import MCPServer
except ImportError:  # v1
    from mcp.server.fastmcp import FastMCP as MCPServer

from evolab.archive import Archive
from evolab.problem import find_problem, list_problems
from evolab.runner import evaluate as _evaluate

mcp = MCPServer("evolab")


@mcp.tool(structured_output=True)
def problems() -> list[dict]:
    """List the problems available in the arena, with title, summary and whether higher or lower scores are better."""
    return [
        {"name": p.name, "title": p.title, "direction": p.direction, "summary": p.summary}
        for p in list_problems()
    ]


@mcp.tool(structured_output=True)
def problem(name: str) -> dict:
    """Full statement of a problem: the candidate contract, rules, scoring, the baseline code,
    and the current top-5 leaderboard. Read this before writing any candidate."""
    p = find_problem(name)
    arch = Archive()
    return {
        "name": p.name,
        "direction": p.direction,
        "statement": p.statement,
        "baseline_code": p.baseline_code,
        "stats": arch.stats(p),
        "leaderboard": [c.summary() for c in arch.top(p, 5)],
    }


@mcp.tool(structured_output=True)
def sample_parents(name: str, k: int = 3) -> list[dict]:
    """Pick k stored candidates to build on: the current best plus diverse others.
    Returns their code, score and per-instance metrics. Use them as inspiration;
    combine ideas across parents rather than tweaking only the best one."""
    p = find_problem(name)
    return [
        {**c.summary(), "code": c.code, "metrics": c.metrics}
        for c in Archive().sample_parents(p, k)
    ]


@mcp.tool(structured_output=True)
def evaluate(name: str, code: str) -> dict:
    """Dry-run: score candidate source code on the dev split WITHOUT storing it.
    Returns valid, score, metrics and feedback (why it failed, per-instance numbers)."""
    return _evaluate(find_problem(name), code, "dev").to_dict()


@mcp.tool(structured_output=True)
def submit(name: str, code: str, parent_id: int | None = None, note: str = "", author: str = "agent") -> dict:
    """Score candidate source code on the dev split and store it in the shared archive.
    parent_id: the candidate this one was derived from (keeps the lineage).
    note: one line on the idea tried, so later agents can learn from it.
    Identical code is not re-evaluated; the stored result is returned."""
    p = find_problem(name)
    arch = Archive()
    cand, cached = arch.submit(p, code, parent_id, author, note)
    best = arch.top(p, 1)
    return {
        **cand.summary(),
        "metrics": cand.metrics,
        "feedback": cand.feedback,
        "cached": cached,
        "is_best": bool(best and best[0].id == cand.id),
    }


@mcp.tool(structured_output=True)
def leaderboard(name: str, n: int = 10) -> dict:
    """Top-n valid candidates for a problem (without code), plus submission counts."""
    p = find_problem(name)
    arch = Archive()
    return {"stats": arch.stats(p), "top": [c.summary() for c in arch.top(p, n)]}


@mcp.tool(structured_output=True)
def candidate(candidate_id: int) -> dict:
    """Code, metrics and feedback of one stored candidate."""
    c = Archive().get(candidate_id)
    return {**c.summary(), "code": c.code, "metrics": c.metrics, "feedback": c.feedback}


def run() -> None:
    mcp.run()


if __name__ == "__main__":
    run()
