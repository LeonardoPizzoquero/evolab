from __future__ import annotations

import tomllib
from pathlib import Path

import evolab


def test_module_and_package_have_the_same_version() -> None:
    project = tomllib.loads((Path(__file__).parents[1] / "pyproject.toml").read_text(encoding="utf-8"))
    assert evolab.__version__ == project["project"]["version"]
