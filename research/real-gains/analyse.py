"""Repeats every number of the study from versions.csv and new-runs.csv.

pip install numpy scipy matplotlib
python analyse.py            # numbers
python analyse.py --images   # numbers and charts, in English and Portuguese
"""

from __future__ import annotations

import csv
import itertools
import statistics
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.stats import binomtest

HERE = Path(__file__).parent
Row = dict[str, float]


def problem_of(name: str) -> str:
    return name.split("-", maxsplit=1)[0]


def load_rounds() -> dict[str, list[Row]]:
    rounds: dict[str, list[Row]] = defaultdict(list)
    with (HERE / "versions.csv").open(encoding="utf-8") as file:
        for r in csv.DictReader(file):
            rounds[r["round"]].append(
                {
                    "id": int(r["version"]),
                    "dev": float(r["dev"]),
                    "closed": float(r["closed"]),
                    "bytes": int(r["bytes"]),
                }
            )
    return rounds


def new_bests(versions: list[Row]) -> list[Row]:
    chain: list[Row] = []
    for v in versions:
        if not chain or v["dev"] > chain[-1]["dev"]:
            chain.append(v)
    return chain


def moves(chain: list[Row]) -> list[float]:
    """What each new best did on closed data."""
    return [after["closed"] - before["closed"] for before, after in itertools.pairwise(chain)]


def kept(chain: list[Row]) -> float:
    return (chain[-1]["closed"] - chain[0]["closed"]) / (chain[-1]["dev"] - chain[0]["dev"])


def halves(chain: list[Row]) -> tuple[float, float]:
    rises = [m > 0 for m in moves(chain)]
    middle = len(rises) // 2
    return float(np.mean(rises[:middle])), float(np.mean(rises[middle:]))


def part_one(rounds: dict[str, list[Row]]) -> None:
    chains = {name: new_bests(v) for name, v in rounds.items()}
    print(f"{sum(map(len, rounds.values()))} versions, {len(rounds)} rounds")
    for name, chain in chains.items():
        m = moves(chain)
        first, second = halves(chain)
        print(
            f"{name:12} dev {chain[0]['dev']:10.4f} -> {chain[-1]['dev']:10.4f}  closed {chain[0]['closed']:10.4f} -> "
            f"{chain[-1]['closed']:10.4f}  kept {kept(chain):5.2f}  new bests {len(m):2}: {sum(x > 0 for x in m):2} rise, "
            f"{sum(x == 0 for x in m)} same, {sum(x < 0 for x in m)} fall  halves {first:.2f} {second:.2f}"
        )
    everything = [x for chain in chains.values() for x in moves(chain)]
    print("all new bests", len(everything), "rise", round(np.mean([x > 0 for x in everything]), 3))

    tested = {n: c for n, c in chains.items() if n != "names"}  # the names round was seen before the rule
    table = np.array([(sum(x > 0 for x in moves(c)), len(moves(c))) for c in tested.values()])
    rng = np.random.default_rng(1)
    draws = [table[rng.integers(0, len(table), len(table))] for _ in range(5000)]
    spread = np.quantile([d[:, 0].sum() / d[:, 1].sum() for d in draws], [0.025, 0.975])
    print(
        f"T1 share that rises: {table[:, 0].sum() / table[:, 1].sum():.3f}, 95% interval {spread.round(2)} (predicted: < 0.70)"
    )
    gaps = [first - second for first, second in map(halves, tested.values()) if first != second]
    better = sum(g > 0 for g in gaps)
    p = binomtest(better, len(gaps), alternative="greater").pvalue
    print(f"T2 first half better in {better} of {len(gaps)} rounds that differ, p = {p:.3f}")

    # Explored after the results were known.
    half = [
        (c[len(c) // 2]["closed"] - c[0]["closed"]) / (c[-1]["closed"] - c[0]["closed"])
        for n, c in chains.items()
        if kept(c) > 0
    ]
    print(
        f"half of the new bests already give {statistics.median(half):.0%} of the closed gain (median of {len(half)} rounds)"
    )
    size, rises = [], []
    for c in chains.values():
        total = c[-1]["dev"] - c[0]["dev"]
        size += [(b["dev"] - a["dev"]) / total for a, b in itertools.pairwise(c)]
        rises += [x > 0 for x in moves(c)]
    small = np.array(size) <= 0.01
    print(
        f"steps up to 1% of the gain rise {np.mean(np.array(rises)[small]):.2f} ({small.sum()}), larger ones {np.mean(np.array(rises)[~small]):.2f} ({(~small).sum()})"
    )


def ranks(values: list[float]) -> list[float]:
    return [sum(y < x for y in values) + (sum(y == x for y in values) + 1) / 2 for x in values]


def load_runs() -> list[dict[str, str]]:
    with (HERE / "new-runs.csv").open(encoding="utf-8") as file:
        return list(csv.DictReader(file))


def part_two(runs: list[dict[str, str]]) -> None:
    observed, cases = 0.0, [0.0]
    for task in ("same-person", "person-names"):
        mine = [r for r in runs if r["task"] == task]
        order = ranks([float(r["winner_closed"]) for r in mine])
        real = [i for i, r in enumerate(mine) if r["examples"] == "real"]
        observed += sum(order[i] for i in real)
        options = [
            sum(order[i] for i in chosen) for chosen in itertools.combinations(range(len(mine)), len(real))
        ]
        cases = [a + b for a in cases for b in options]
        for kind in ("invented", "real"):
            print(
                task,
                kind,
                "closed mean",
                round(statistics.mean(float(r["winner_closed"]) for r in mine if r["examples"] == kind), 4),
            )
    print(
        f"T3 real examples give the better algorithm: p = {sum(c >= observed for c in cases) / len(cases):.4f}"
    )
    for kind in ("invented", "real"):
        share = [
            (float(r["winner_closed"]) - float(r["start_closed"]))
            / (float(r["winner_dev"]) - float(r["start_dev"]))
            for r in runs
            if r["examples"] == kind
        ]
        print(f"T4 gain kept, {kind}: median {statistics.median(share):.2f}")


if __name__ == "__main__":
    all_rounds, all_runs = load_rounds(), load_runs()
    part_one(all_rounds)
    part_two(all_runs)
    if "--images" in sys.argv:
        from charts import draw

        draw(all_rounds, all_runs)
