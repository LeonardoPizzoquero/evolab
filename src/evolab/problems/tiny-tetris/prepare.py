"""The games are defined by their seeds, so there is almost nothing to build."""

import json
from pathlib import Path

SPLITS = {
    "dev": {"first_seed": 1_000_003, "games": 64},
    "holdout": {"first_seed": 777_000_011, "games": 1000},
}


def prepare(data_dir: Path) -> None:
    for split, seeds in SPLITS.items():
        (data_dir / split).mkdir(parents=True, exist_ok=True)
        (data_dir / split / "games.json").write_text(json.dumps(seeds), encoding="utf-8")
