"""The autonomous loop, driven by fake agents against the fast toy problem."""

from __future__ import annotations

import io
import json
import re
import sys
import time
from pathlib import Path
from typing import Any

import pytest

from evolab import Problem, cli, find_problem
from evolab.archive import Archive
from evolab.cli import main
from evolab.evolve import (
    MUTATIONS,
    AgentError,
    EvolveConfig,
    build_prompt,
    evolve,
    extract_candidate,
    resolve_agent,
    run_agent,
)


def climbing_agent(prompt: str) -> str:
    """Reads the best parent's f(3) from the prompt and answers with f(x) = that + 1."""
    best = max(int(v) for v in re.findall(r"f\(3\) = (-?\d+)", prompt))
    return f"Sure.\n```python\ndef f(x):\n    return {best + 1}\n```\nNOTE: plus one\n"


def config(generations: int, workers: int = 1, **kwargs: object) -> EvolveConfig:
    return EvolveConfig(agent=["unused"], generations=generations, workers=workers, **kwargs)  # type: ignore[arg-type]


def test_extract_candidate_takes_last_block_and_note() -> None:
    reply = "```python\nold = 1\n```\ntext\n```py\ndef f(x):\n    return 2\n```\nNOTE: second try\n"
    assert extract_candidate(reply) == ("def f(x):\n    return 2\n", "second try")


def test_extract_candidate_without_code_fails() -> None:
    with pytest.raises(AgentError, match="no code block"):
        extract_candidate("I would change the threshold.")


def test_resolve_agent_presets_and_commands() -> None:
    assert resolve_agent("claude")[:2] == ["claude", "-p"]
    assert resolve_agent("my-agent --fast 'two words'") == ["my-agent", "--fast", "two words"]
    assert resolve_agent(["a", "b"]) == ["a", "b"]


def test_prompt_has_statement_parents_feedback_and_format(toy_problem: Problem) -> None:
    archive = Archive()
    parent, _ = archive.submit(toy_problem, toy_problem.baseline_code, None, "baseline", "baseline")
    bad, _ = archive.submit(toy_problem, "x = 1\n", parent.id, "t", "broken")
    prompt = build_prompt(toy_problem, [parent], "refine", archive.stats(toy_problem), [bad])
    assert "Define f(x)." in prompt  # statement
    assert "f(3) = 3" in prompt  # parent feedback
    assert "def f(x):" in prompt  # parent code
    assert "## Reference: `helpers.py`" in prompt  # context files from problem.toml
    assert "def double(x):" in prompt
    assert "missing f(x)" in prompt  # recent failure
    assert "NOTE:" in prompt  # answer format
    assert "holdout" not in prompt.lower()


def test_focus_reaches_every_prompt(toy_problem: Problem) -> None:
    prompts: list[str] = []

    def recording_agent(prompt: str) -> str:
        prompts.append(prompt)
        return climbing_agent(prompt)

    evolve(toy_problem, config(2, focus="Keep f tiny."), agent=recording_agent)
    assert len(prompts) == 2
    assert all("## Focus of this run\n\nKeep f tiny." in p for p in prompts)
    archive = Archive()
    plain = build_prompt(toy_problem, archive.top(toy_problem, 1), "refine", archive.stats(toy_problem))
    assert "Focus of this run" not in plain


def test_evolve_climbs_and_records_lineage(toy_problem: Problem) -> None:
    seen = []
    gens = evolve(toy_problem, config(4, families=1), agent=climbing_agent, on_generation=seen.append)
    assert [g.index for g in gens] == [0, 1, 2, 3]
    assert len(seen) == 4
    assert [g.score for g in gens] == [4, 5, 6, 7]
    assert all(g.is_best and g.valid for g in gens)
    archive = Archive()
    best = archive.top(toy_problem, 1)[0]
    assert best.score == 7
    assert best.parent_id is not None
    assert archive.get(best.parent_id).score == 6
    assert best.author == "evolve"
    assert best.note.startswith("[")
    assert archive.get(1).author == "baseline"  # seeded automatically


def test_evolve_parallel_workers(toy_problem: Problem) -> None:
    gens = evolve(toy_problem, config(6, workers=3), agent=climbing_agent)
    assert len(gens) == 6
    assert all(g.valid for g in gens)
    assert {g.mutation for g in gens} <= set(MUTATIONS)
    assert {g.branch for g in gens} == {0, 1, 2}  # one branch per family


def test_evolve_survives_bad_agents(toy_problem: Problem) -> None:
    replies = iter(["no code here", "```python\nx = 1\n```", "```python\ndef f(x):\n    return x\n```"])
    gens = evolve(toy_problem, config(3), agent=lambda _prompt: next(replies))
    assert "no code block" in gens[0].error
    assert gens[1].valid is False
    assert "missing f(x)" in Archive().get(gens[1].candidate_id or 0).feedback
    assert gens[2].cached  # identical to the baseline
    assert not any(g.is_best for g in gens)


def test_evolve_respects_time_budget(toy_problem: Problem) -> None:
    def slow_agent(prompt: str) -> str:
        time.sleep(0.2)
        return climbing_agent(prompt)

    gens = evolve(toy_problem, config(50, max_minutes=0.1 / 60), agent=slow_agent)
    assert len(gens) == 1


def write_agent_script(tmp_path: Path, body: str) -> list[str]:
    script = tmp_path / "agent.py"
    script.write_text(body, encoding="utf-8")
    return [sys.executable, str(script)]


def test_run_agent_command(tmp_path: Path) -> None:
    cmd = write_agent_script(
        tmp_path,
        "import sys\n"
        "sys.stdin.reconfigure(encoding='utf-8')\n"
        "sys.stdout.reconfigure(encoding='utf-8')\n"
        "print(sys.stdin.read().upper())\n",
    )
    assert run_agent(cmd, "ação", 30).strip() == "AÇÃO"


def test_run_agent_errors(tmp_path: Path) -> None:
    failing = write_agent_script(tmp_path, "import sys\nsys.exit('quota exceeded')\n")
    with pytest.raises(AgentError, match="quota exceeded"):
        run_agent(failing, "", 30)
    slow = write_agent_script(tmp_path, "import time\ntime.sleep(5)\n")
    with pytest.raises(AgentError, match="exceeded"):
        run_agent(slow, "", 0.5)
    with pytest.raises(AgentError, match="not found"):
        run_agent(["evolab-no-such-agent-binary"], "", 5)
    with pytest.raises(AgentError, match="empty"):
        run_agent([], "", 5)


def test_cli_evolve_with_command_agent(
    toy_problem: Problem, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    agent = write_agent_script(
        tmp_path, "print('```python\\ndef f(x):\\n    return 10\\n```\\nNOTE: constant ten')\n"
    )
    command = " ".join(f'"{part}"' for part in agent)
    assert main(["evolve", "toy", "--agent", command, "-g", "2", "--json"]) == 0
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert lines[0]["score"] == 10
    assert lines[0]["is_best"]
    assert lines[1]["cached"]
    assert lines[-1]["summary"]["best"]["score"] == 10

    assert main(["evolve", "toy", "--agent", command, "-g", "1", "--model", "x", "--focus", "speed"]) == 0
    out = capsys.readouterr().out
    assert "agent error" in out or "(duplicate)" in out
    assert "done: 1 generations" in out


def test_cli_evolve_keeps_a_report_up_to_date(
    toy_problem: Problem, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    agent = write_agent_script(tmp_path, "print('```python\\ndef f(x):\\n    return 10\\n```\\nNOTE: ten')\n")
    command = " ".join(f'"{part}"' for part in agent)
    page = tmp_path / "run.html"
    states: list[str] = []
    real = cli.write_report

    def spy(*args: Any) -> None:
        real(*args)
        text = page.read_text(encoding="utf-8")
        states.append(next((s for s in ("0 of 2", "1 of 2", "2 of 2") if s in text), "finished"))

    monkeypatch.setattr(cli, "write_report", spy)
    assert main(["evolve", "toy", "--agent", command, "-g", "2", "--report", str(page)]) == 0
    assert states == ["0 of 2", "1 of 2", "2 of 2", "finished"]

    def unwritable(*args: Any) -> None:
        raise PermissionError("file in use")

    monkeypatch.setattr(cli, "write_report", unwritable)
    assert main(["evolve", "toy", "--agent", command, "-g", "1", "--report", str(page)]) == 0
    assert "report not written" in capsys.readouterr().err
    assert main(["evolve", "toy", "--report", "run.txt"]) == 2


def test_cli_evolve_survives_a_console_that_cannot_encode_the_note(
    toy_problem: Problem, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Regression: on a Windows console (cp1252) a note with "→" crashed the whole run.
    agent = write_agent_script(
        tmp_path,
        "import sys\n"
        "sys.stdout.reconfigure(encoding='utf-8')\n"
        "print('```python\\ndef f(x):\\n    return 10\\n```\\nNOTE: x \\u2192 10')\n",
    )
    raw = io.BytesIO()
    console = io.TextIOWrapper(raw, encoding="cp1252", errors="strict")
    monkeypatch.setattr(sys, "stdout", console)
    command = " ".join(f'"{part}"' for part in agent)
    assert main(["evolve", "toy", "--agent", command, "-g", "1"]) == 0
    console.flush()
    assert "x \\u2192 10" in raw.getvalue().decode("cp1252")


def test_problems_can_ask_for_another_language(toy_problem: Problem) -> None:
    toml = toy_problem.path / "problem.toml"
    toml.write_text(toml.read_text() + 'language = "rust"\n')
    (toy_problem.path / "baseline.rs").write_text("fn f(x: i64) -> i64 { x }\n")
    (toy_problem.path / "evaluator.py").write_text(
        "def evaluate(candidate_path, data_dir, split, workdir):\n"
        "    ok = candidate_path.endswith('candidate.rs')\n"
        "    return {'valid': ok, 'score': float(len(open(candidate_path).read()))}\n"
    )
    seen: list[str] = []

    def agent(prompt: str) -> str:
        seen.append(prompt)
        return "```rust\nfn f(x: i64) -> i64 { x + 1 + 1 }\n```\nNOTE: add"

    (gen,) = evolve(find_problem("toy"), config(1), agent=agent)
    assert gen.valid
    assert gen.is_best
    assert "```rust\nfn f(x: i64) -> i64 { x }" in seen[0]
    assert "single ```rust code block" in seen[0]


def test_unknown_language_is_rejected(toy_problem: Problem) -> None:
    toml = toy_problem.path / "problem.toml"
    toml.write_text(toml.read_text() + 'language = "cobol"\n')
    with pytest.raises(ValueError, match="language must be one of"):
        find_problem("toy")
