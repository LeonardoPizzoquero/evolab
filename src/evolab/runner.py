"""Runs a problem's evaluator on a candidate, in a separate isolated process.

The evaluator itself decides how to sandbox the candidate further (for example,
running compress and decompress in different processes). This module only
guarantees that nothing a candidate does can reach the caller's process, and
that a hung evaluation is killed after the problem's timeout.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from evolab.problem import SPLITS, Problem

HARNESS = Path(__file__).parent / "_harness.py"


@dataclass
class EvalResult:
    valid: bool
    score: float | None
    metrics: dict[str, Any] = field(default_factory=dict)
    feedback: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def evaluate(problem: Problem, code: str, split: str = "dev") -> EvalResult:
    """Evaluate candidate source `code` on `split` ("dev" or "holdout")."""
    if split not in SPLITS:
        raise ValueError(f"split must be one of {SPLITS}")
    data_dir = problem.ensure_data()
    with tempfile.TemporaryDirectory(prefix="evolab-") as tmp:
        tmp_path = Path(tmp)
        cand = tmp_path / problem.candidate_file
        cand.write_text(code, encoding="utf-8")
        work = tmp_path / "work"
        work.mkdir()
        cmd = [
            sys.executable,
            "-I",
            str(HARNESS),
            str(problem.path / "evaluator.py"),
            str(cand),
            str(data_dir),
            split,
            str(work),
        ]
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                check=False,
                timeout=problem.timeout_s,
                cwd=work,
            )
        except subprocess.TimeoutExpired:
            return EvalResult(False, None, {}, f"evaluation exceeded {problem.timeout_s:.0f}s timeout")
    lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("EVOLAB_RESULT ")]
    if proc.returncode != 0 or not lines:
        tail = (proc.stderr or proc.stdout)[-2000:]
        return EvalResult(False, None, {}, f"evaluator crashed (exit {proc.returncode}):\n{tail}")
    raw = json.loads(lines[-1].removeprefix("EVOLAB_RESULT "))
    return EvalResult(
        valid=bool(raw.get("valid")),
        score=raw.get("score") if raw.get("valid") else None,
        metrics=raw.get("metrics", {}),
        feedback=raw.get("feedback", ""),
    )
