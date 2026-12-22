"""The archive: every candidate ever evaluated, with its lineage and scores.

Stored in SQLite at EVOLAB_HOME/archive.db so that several agents (or several
sessions of one agent) can share one population.
"""

from __future__ import annotations

import hashlib
import json
import random
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from evolab.problem import Problem, home
from evolab.runner import EvalResult, evaluate

SCHEMA = """
CREATE TABLE IF NOT EXISTS candidates (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    problem     TEXT NOT NULL,
    parent_id   INTEGER,
    code        TEXT NOT NULL,
    code_hash   TEXT NOT NULL,
    valid       INTEGER NOT NULL,
    score       REAL,
    metrics     TEXT NOT NULL,
    feedback    TEXT NOT NULL,
    holdout     REAL,
    author      TEXT NOT NULL,
    note        TEXT NOT NULL,
    created_at  REAL NOT NULL,
    kind        TEXT NOT NULL DEFAULT '',
    branch      INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_problem_score ON candidates(problem, valid, score);
CREATE INDEX IF NOT EXISTS idx_hash ON candidates(problem, code_hash);
"""


@dataclass
class Candidate:
    id: int
    problem: str
    parent_id: int | None
    code: str
    valid: bool
    score: float | None
    metrics: dict[str, Any]
    feedback: str
    holdout: float | None
    author: str
    note: str
    created_at: float
    kind: str = ""  # what `evolve` asked for; empty for other candidates
    branch: int = 0  # see evolab.search

    def summary(self) -> dict[str, Any]:
        """Everything except the code (for listings)."""
        return {
            "id": self.id,
            "parent_id": self.parent_id,
            "valid": self.valid,
            "score": self.score,
            "holdout": self.holdout,
            "author": self.author,
            "note": self.note,
            "lines": self.code.count("\n") + 1,
        }


def _hash(code: str) -> str:
    return hashlib.sha256(code.strip().encode()).hexdigest()[:16]


class Archive:
    def __init__(self, path: Path | None = None):
        self.path = path or home() / "archive.db"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path, timeout=60)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self._add_missing_columns()

    def _add_missing_columns(self) -> None:
        """Archives made before 0.6 have no families."""
        have = {row["name"] for row in self.db.execute("PRAGMA table_info(candidates)")}
        for name, kind in (("kind", "TEXT NOT NULL DEFAULT ''"), ("branch", "INTEGER NOT NULL DEFAULT 0")):
            if name not in have:
                self.db.execute(f"ALTER TABLE candidates ADD COLUMN {name} {kind}")
        self.db.commit()

    def close(self) -> None:
        self.db.close()

    def _row(self, r: sqlite3.Row) -> Candidate:
        return Candidate(
            id=r["id"],
            problem=r["problem"],
            parent_id=r["parent_id"],
            code=r["code"],
            valid=bool(r["valid"]),
            score=r["score"],
            metrics=json.loads(r["metrics"]),
            feedback=r["feedback"],
            holdout=r["holdout"],
            author=r["author"],
            note=r["note"],
            created_at=r["created_at"],
            kind=r["kind"],
            branch=r["branch"],
        )

    def get(self, cid: int) -> Candidate:
        r = self.db.execute("SELECT * FROM candidates WHERE id=?", (cid,)).fetchone()
        if r is None:
            raise KeyError(f"no candidate with id {cid}")
        return self._row(r)

    def submit(
        self,
        problem: Problem,
        code: str,
        parent_id: int | None = None,
        author: str = "unknown",
        note: str = "",
        *,
        kind: str = "",
        branch: int = 0,
    ) -> tuple[Candidate, bool]:
        """Evaluate on dev and store. Returns (candidate, was_cached)."""
        h = _hash(code)
        r = self.db.execute(
            "SELECT * FROM candidates WHERE problem=? AND code_hash=? ORDER BY id LIMIT 1",
            (problem.name, h),
        ).fetchone()
        if r is not None:
            return self._row(r), True
        res: EvalResult = evaluate(problem, code, "dev")
        cur = self.db.execute(
            "INSERT INTO candidates (problem,parent_id,code,code_hash,valid,score,metrics,"
            "feedback,holdout,author,note,created_at,kind,branch) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                problem.name,
                parent_id,
                code,
                h,
                int(res.valid),
                res.score,
                json.dumps(res.metrics),
                res.feedback,
                None,
                author,
                note,
                time.time(),
                kind,
                branch,
            ),
        )
        self.db.commit()
        assert cur.lastrowid is not None
        return self.get(cur.lastrowid), False

    def validate_holdout(self, problem: Problem, cid: int) -> EvalResult:
        """Holdout evaluation. Meant for humans deciding what to publish, not for the loop."""
        cand = self.get(cid)
        res = evaluate(problem, cand.code, "holdout")
        self.db.execute("UPDATE candidates SET holdout=? WHERE id=?", (res.score, cid))
        self.db.commit()
        return res

    def top(self, problem: Problem, n: int = 10) -> list[Candidate]:
        order = "DESC" if problem.direction == "maximize" else "ASC"
        rows = self.db.execute(
            f"SELECT * FROM candidates WHERE problem=? AND valid=1 ORDER BY score {order}, id LIMIT ?",
            (problem.name, n),
        ).fetchall()
        return [self._row(r) for r in rows]

    def history(self, problem: Problem) -> list[Candidate]:
        """Every candidate, valid or not, in the order they were stored."""
        rows = self.db.execute("SELECT * FROM candidates WHERE problem=? ORDER BY id", (problem.name,))
        return [self._row(r) for r in rows.fetchall()]

    def stats(self, problem: Problem) -> dict[str, int]:
        r = self.db.execute(
            "SELECT COUNT(*) n, SUM(valid) v FROM candidates WHERE problem=?", (problem.name,)
        ).fetchone()
        return {"submitted": r["n"] or 0, "valid": r["v"] or 0}

    def recent_failures(self, problem: Problem, n: int = 3) -> list[Candidate]:
        """The latest invalid candidates, so a mutator can avoid repeating their mistakes."""
        rows = self.db.execute(
            "SELECT * FROM candidates WHERE problem=? AND valid=0 ORDER BY id DESC LIMIT ?",
            (problem.name, n),
        ).fetchall()
        return [self._row(r) for r in rows]

    def sample_parents(self, problem: Problem, k: int = 3, seed: int | None = None) -> list[Candidate]:
        """Exploit + explore: the best candidate, then random picks from the top 20
        and from all valid candidates (keeps diversity, avoids collapsing onto one idea)."""
        rng = random.Random(seed)
        elite = self.top(problem, 20)
        if not elite:
            return []
        picks = [elite[0]]
        rows = self.db.execute(
            "SELECT * FROM candidates WHERE problem=? AND valid=1", (problem.name,)
        ).fetchall()
        pool_all = [self._row(r) for r in rows]
        while len(picks) < min(k, len(pool_all)):
            pool = elite if rng.random() < 0.6 else pool_all
            c = rng.choice(pool)
            if c.id not in {p.id for p in picks}:
                picks.append(c)
        return picks
