# AGENTS.md

Instructions for AI agents working **on** this repository. To **use** evolab as
a tool, see `llms.txt` and `skills/evolab/SKILL.md`.

## Setup and checks

```bash
pip install -e ".[mcp,dev]"
pytest -q            # about 15 s; generates test data on first run
```

On Windows, if the repository path is very long, create the virtualenv in a
short path (DLL loading fails on long paths).

## Layout

- `src/evolab/problem.py`: problem discovery (`problem.toml`), data preparation
- `src/evolab/runner.py` + `_harness.py`: runs an evaluator in an isolated subprocess
- `src/evolab/archive.py`: SQLite archive, leaderboard, parent sampling
- `src/evolab/cli.py`: CLI (every command supports `--json`)
- `src/evolab/mcp_server.py`: MCP tools (MCP Python SDK v2, `MCPServer`)
- `src/evolab/problems/<name>/`: built-in problems
- `examples/<problem>/`: notable candidates, referenced from the README results table

## Rules

- **Never expose the holdout split through MCP.** Agents optimize on dev; humans validate.
- Every evaluator must fail closed: any error means `valid: false`, never a score.
- A new problem needs a test that a cheating candidate is rejected.
- Keep the core dependency-free (stdlib only). `mcp` stays an optional extra.
- Evaluator feedback should say *where* a candidate wins or loses (per instance), not only the total.
