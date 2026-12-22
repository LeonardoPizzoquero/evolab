"""Problem discovery and metadata.

A problem is a directory containing:

    problem.toml   metadata (name, title, direction, timeout_s, summary, and an
                   optional `context` list of reference files, relative to the
                   problem folder, that `evolab evolve` shows to the agent, and
                   an optional `language` for the candidates, python by default,
                   and optional `max_code_kb` and `best_possible` (score), told to the agent)
    README.md      the full statement shown to agents
    evaluator.py   defines evaluate(candidate_path, data_dir, split, workdir) -> dict
    baseline.py    a valid reference candidate (baseline.rs for rust, and so on)
    prepare.py     optional; defines prepare(data_dir) to build the instances

Problems are found in the built-in `evolab/problems` folder and in every folder
listed in the EVOLAB_PROBLEMS environment variable (os.pathsep-separated).
"""

from __future__ import annotations

import importlib.util
import os
import shutil
import tomllib
from dataclasses import dataclass
from pathlib import Path

BUILTIN_DIR = Path(__file__).parent / "problems"
SPLITS = ("dev", "holdout")
EXTENSIONS = {
    "python": "py",
    "rust": "rs",
    "c": "c",
    "cpp": "cpp",
    "go": "go",
    "javascript": "js",
    "typescript": "ts",
}


def home() -> Path:
    """Where evolab keeps data and archives (EVOLAB_HOME, default ./.evolab)."""
    return Path(os.environ.get("EVOLAB_HOME", ".evolab")).resolve()


@dataclass(frozen=True)
class Problem:
    name: str
    title: str
    summary: str
    direction: str  # "maximize" or "minimize"
    timeout_s: float
    path: Path
    context_files: tuple[str, ...] = ()
    language: str = "python"  # what candidates are written in; the evaluator builds and runs them
    max_code_kb: float | None = None  # shown with the size of the parents; the evaluator enforces it
    best_possible: float | None = None  # for example, 1.0 for an accuracy

    @property
    def candidate_file(self) -> str:
        return f"candidate.{EXTENSIONS[self.language]}"

    @property
    def statement(self) -> str:
        return (self.path / "README.md").read_text(encoding="utf-8")

    @property
    def context(self) -> dict[str, str]:
        """Reference files declared in problem.toml (for example, the library a candidate may import)."""
        return {name: (self.path / name).read_text(encoding="utf-8") for name in self.context_files}

    @property
    def baseline_code(self) -> str:
        return (self.path / f"baseline.{EXTENSIONS[self.language]}").read_text(encoding="utf-8")

    @property
    def data_dir(self) -> Path:
        return home() / "data" / self.name

    def better(self, a: float, b: float) -> bool:
        return a > b if self.direction == "maximize" else a < b

    def ensure_data(self) -> Path:
        """Build the instances on first use (deterministic, via prepare.py)."""
        marker = self.data_dir / ".ready"
        if marker.exists():
            return self.data_dir
        prep = self.path / "prepare.py"
        if prep.exists():
            spec = importlib.util.spec_from_file_location(f"evolab_prepare_{self.name}", prep)
            if spec is None or spec.loader is None:
                raise ImportError(f"cannot load {prep}")
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            self.data_dir.mkdir(parents=True, exist_ok=True)
            mod.prepare(self.data_dir)
        else:
            src = self.path / "data"
            if not src.exists():
                raise FileNotFoundError(f"problem {self.name!r} has neither prepare.py nor data/")
            shutil.copytree(src, self.data_dir, dirs_exist_ok=True)
        marker.write_text("ok", encoding="utf-8")
        return self.data_dir


def _search_dirs() -> list[Path]:
    dirs = [BUILTIN_DIR]
    extra = os.environ.get("EVOLAB_PROBLEMS", "")
    dirs += [Path(p) for p in extra.split(os.pathsep) if p]
    return dirs


def _load(path: Path) -> Problem:
    meta = tomllib.loads((path / "problem.toml").read_text(encoding="utf-8"))
    direction = meta.get("direction", "maximize")
    if direction not in ("maximize", "minimize"):
        raise ValueError(f"{path}: direction must be maximize or minimize")
    language = meta.get("language", "python")
    if language not in EXTENSIONS:
        raise ValueError(f"{path}: language must be one of {', '.join(EXTENSIONS)}")
    limits = {key: float(meta[key]) for key in ("max_code_kb", "best_possible") if key in meta}
    return Problem(
        name=meta["name"],
        title=meta.get("title", meta["name"]),
        summary=meta.get("summary", ""),
        direction=direction,
        timeout_s=float(meta.get("timeout_s", 120)),
        path=path.resolve(),
        context_files=tuple(meta.get("context", ())),
        language=language,
        max_code_kb=limits.get("max_code_kb"),
        best_possible=limits.get("best_possible"),
    )


def list_problems() -> list[Problem]:
    found: dict[str, Problem] = {}
    for d in _search_dirs():
        if not d.is_dir():
            continue
        for sub in sorted(d.iterdir()):
            if (sub / "problem.toml").exists():
                p = _load(sub)
                found.setdefault(p.name, p)
    return list(found.values())


def find_problem(name: str) -> Problem:
    for p in list_problems():
        if p.name == name:
            return p
    names = ", ".join(p.name for p in list_problems()) or "(none)"
    raise KeyError(f"unknown problem {name!r}; available: {names}")
