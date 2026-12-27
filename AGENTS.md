# AGENTS.md

Guidance for AI coding agents (and humans) working **on** this repository.
To **use** evolab as a tool, read [`llms.txt`](llms.txt) and the
[skill](skills/evolab/SKILL.md) instead.

## Project in one paragraph

evolab is an algorithm-evolution arena. A *problem* is a folder with a strict
evaluator; *candidates* are Python files that agents write; every evaluated
candidate is stored with its lineage in a SQLite *archive*. Agents drive the
loop through the CLI or the MCP server. A hidden *holdout* split (with
distribution shift) is never exposed to agents; humans use it to confirm a
result before publishing it.

## Setup

```bash
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[mcp,dev]"
```

On Windows, if the repository path is very long, create the virtualenv in a
short path: some DLLs fail to load from long paths.

## Checks (all must pass before a commit)

| Command | What it checks |
|---|---|
| `ruff check .` | lint (pycodestyle, pyflakes, isort, bugbear, pyupgrade, naming, pylint subset) |
| `ruff format --check .` | formatting (run `ruff format .` to fix) |
| `mypy` | strict type checking of `src/evolab` (built-in problems excluded: they run as standalone scripts) |
| `pytest --cov` | tests (~25 s); fails below 90% coverage |

CI runs lint and types on Python 3.13, and tests on Linux and Windows with Python 3.11 and
3.13, and on macOS with Python 3.13 only (hosted macOS runners queue for long).

## Layout

| Path | Contents |
|---|---|
| `src/evolab/problem.py` | problem discovery (`problem.toml`, `EVOLAB_PROBLEMS`), data preparation |
| `src/evolab/runner.py`, `_harness.py` | runs a problem's evaluator in an isolated subprocess with a timeout |
| `src/evolab/archive.py` | SQLite archive: dedup by code hash, leaderboard, parent sampling, holdout scores |
| `src/evolab/evolve.py` | autonomous loop: prompt building, agent command, candidate extraction, parallel generations |
| `src/evolab/search.py` | what each generation works on: families, fresh starts, target score, kinds of change; derived from the archive |
| `src/evolab/report.py` | the visual report: self-contained HTML page and SVG chart, no scripts or network; agent notes are escaped |
| `src/evolab/audit.py` | scores the chain of new bests on the holdout: how much of a run's gain is real |
| `src/evolab/cli.py` | CLI; every command supports `--json` |
| `src/evolab/mcp_server.py` | MCP tools (MCP Python SDK v2, `MCPServer`, structured output) |
| `src/evolab/problems/<name>/` | built-in problems: `problem.toml`, `README.md`, `evaluator.py`, `baseline.py`, `prepare.py` |
| `examples/<problem>/` | notable candidates, referenced from the README results table |
| `research/real-gains/` | the study behind `audit`: predictions, open data, analysis and charts (not part of the package) |
| `docs/writing-a-problem.md` | evaluator contract and anti-cheating checklist |
| `tests/` | `conftest.py` provides an isolated `EVOLAB_HOME` per test and a fast `toy_problem` |

## Conventions

- **English only**: identifiers, comments, docstrings, docs (except `README.pt-BR.md`) and commit messages.
- **Never expose the holdout split through MCP or `evolve`.** Agents optimize on dev; humans validate.
- **Feedback may reach remote agents**: evaluators must not echo instance data (problem
  `context` files and feedback go into `evolve` prompts).
- **Evaluators fail closed**: any error means `valid: false`, never a score.
- **Every problem ships cheating tests**: candidates that must be rejected.
- **Core stays stdlib-only.** `mcp` is an optional extra imported lazily by the CLI.
- **Types:** full annotations; `mypy --strict` must pass for `src/evolab`.
- Evaluator feedback says *where* a candidate wins or loses (per instance), not only the total.
- README result tables are measured, never estimated; re-measure when an example or evaluator changes.
- Commits follow [Conventional Commits](https://www.conventionalcommits.org/)
  (`feat:`, `fix:`, `refactor:`, `test:`, `docs:`, `chore:`).

## Definition of done

1. All checks in the table above pass locally.
2. New behaviour has tests; bug fixes have a regression test. Machinery changes are
   tested against `toy_problem`, not the slow built-in problem.
3. Docs updated: README (both languages, if user-facing), `llms.txt` and the skill
   if the CLI or MCP surface changed.
