"""Draws the three charts of the study, in English and Portuguese."""

from __future__ import annotations

import statistics
from collections import defaultdict
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
from analyse import halves, moves, new_bests, problem_of

OUT = Path(__file__).parent / "images"
INK, SOFT, GRID, BLUE, ORANGE, GREY = "#191919", "#666666", "#e7e7e7", "#257de0", "#f47230", "#c2c2c2"
mpl.rcParams.update(
    {
        "font.family": ["Segoe UI", "DejaVu Sans"],
        "font.size": 13,
        "text.color": INK,
        "axes.edgecolor": GREY,
        "xtick.color": SOFT,
        "ytick.color": INK,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "svg.hashsalt": "real-gains",
    }
)

NAMES = {
    "codec": ("Log compressor, Python", "Compressor de logs, Python"),
    "meteors": ("Weak meteor showers", "Chuvas de meteoros fracas"),
    "logs": ("Log compressor, Rust", "Compressor de logs, Rust"),
    "roworder": ("Order of table rows", "Ordem das linhas de tabelas"),
    "planets": ("Planets in star light", "Planetas na luz das estrelas"),
    "address": ("Brazilian addresses", "Endereços brasileiros"),
    "tse": ("Same person or not", "É a mesma pessoa?"),
    "tetris": ("Tetris player", "Jogador de Tetris"),
    "names": ("Names in court texts", "Nomes em textos jurídicos"),
    "retrieval": ("Search in Portuguese", "Busca em português"),
}
WORDS = {
    "steps": (
        "Did each new record also help on data the AI never saw?",
        "Cada novo recorde também ajudou em dados que a IA nunca viu?",
    ),
    "steps2": ("New records of each problem, 230 in all", "Novos recordes de cada problema, 230 no total"),
    "rise": ("improved", "melhorou"),
    "same": ("no change", "não mudou"),
    "fall": ("got worse", "piorou"),
    "halves": (
        "Early records are safer than late ones",
        "Os primeiros recordes são mais seguros que os últimos",
    ),
    "halves2": (
        "Share of new records that also improved on unseen data",
        "Parte dos novos recordes que também melhorou nos dados nunca vistos",
    ),
    "first": ("first half of the run", "primeira metade da rodada"),
    "second": ("second half", "segunda metade"),
    "runs": ("Invented examples lead to worse algorithms", "Exemplos inventados levam a algoritmos piores"),
    "runs2": (
        "Error left on real data, one dot per run. Lower is better",
        "Erro que sobra em dados reais, um ponto por rodada. Menor é melhor",
    ),
    "invented": ("invented\nexamples", "exemplos\ninventados"),
    "real": ("real\nexamples", "exemplos\nreais"),
    "same-person": ("Same person or not", "É a mesma pessoa?"),
    "person-names": ("Names in court texts", "Nomes em textos jurídicos"),
}


def title(fig: plt.Figure, main: str, sub: str) -> None:
    fig.text(0.03, 0.965, main, fontsize=17, fontweight="bold", va="top")
    fig.text(0.03, 0.895, sub, fontsize=13, color=SOFT, va="top")


def save(fig: plt.Figure, name: str, lang: int) -> None:
    OUT.mkdir(exist_ok=True)
    path = OUT / f"{name}{('', '-pt-br')[lang]}.svg"
    fig.savefig(path, metadata={"Date": None}, facecolor="white")
    plt.close(fig)


def by_problem(rounds: dict[str, list[dict[str, float]]]) -> dict[str, list[list[dict[str, float]]]]:
    groups: dict[str, list[list[dict[str, float]]]] = defaultdict(list)
    for name, versions in rounds.items():
        groups[problem_of(name)].append(new_bests(versions))
    return groups


def draw_steps(groups: dict, lang: int) -> None:
    counts = {}
    for name, chains in groups.items():
        m = [x for c in chains for x in moves(c)]
        counts[name] = (sum(x > 0 for x in m), sum(x == 0 for x in m), sum(x < 0 for x in m))
    order = sorted(counts, key=lambda n: counts[n][0] / sum(counts[n]))
    fig, ax = plt.subplots(figsize=(9.6, 6.2))
    fig.subplots_adjust(left=0.29, right=0.95, top=0.77, bottom=0.05)
    for y, name in enumerate(order):
        left, total = 0.0, sum(counts[name])
        for count, colour, ink in zip(counts[name], (BLUE, GREY, ORANGE), ("white", INK, INK), strict=True):
            if count:
                share = 100 * count / total
                ax.barh(y, share, left=left, color=colour, height=0.66, edgecolor="white", linewidth=2)
                ax.text(left + share / 2, y, str(count), ha="center", va="center", color=ink, fontsize=12)
                left += share
    ax.set_yticks(range(len(order)), [NAMES[n][lang] for n in order])
    ax.set(xlim=(0, 100), xticks=[])
    ax.tick_params(length=0)
    for side in ("left", "bottom"):
        ax.spines[side].set_visible(False)
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in (BLUE, GREY, ORANGE)]
    fig.legend(handles, [WORDS[k][lang] for k in ("rise", "same", "fall")], loc="upper left", ncols=3, frameon=False,
               bbox_to_anchor=(0.022, 0.86), handlelength=1, handleheight=1)  # fmt: skip
    title(fig, WORDS["steps"][lang], WORDS["steps2"][lang])
    save(fig, "new-bests", lang)


def draw_halves(groups: dict, lang: int) -> None:
    pairs = {n: np.mean([halves(c) for c in chains], axis=0) * 100 for n, chains in groups.items()}
    order = sorted(pairs, key=lambda n: (pairs[n][1], pairs[n][0]))
    fig, ax = plt.subplots(figsize=(9.6, 6.2))
    fig.subplots_adjust(left=0.29, right=0.95, top=0.77, bottom=0.1)
    for y, name in enumerate(order):
        first, second = pairs[name]
        ax.plot([first, second], [y, y], color=GREY, linewidth=2, zorder=1)
        ax.scatter(first, y, s=110, color="white", edgecolor=BLUE, linewidth=2.5, zorder=3)
        ax.scatter(second, y, s=110, color=BLUE, edgecolor="white", linewidth=1.5, zorder=2)
    ax.set_yticks(range(len(order)), [NAMES[n][lang] for n in order])
    ax.set(xlim=(0, 104), xticks=[0, 25, 50, 75, 100])
    ax.set_xticklabels([f"{x}%" for x in (0, 25, 50, 75, 100)])
    ax.grid(axis="x", color=GRID)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)
    ax.spines["left"].set_visible(False)
    handles = [
        plt.Line2D(
            [],
            [],
            marker="o",
            linestyle="",
            markersize=10,
            markerfacecolor="white",
            markeredgecolor=BLUE,
            markeredgewidth=2.5,
        ),
        plt.Line2D([], [], marker="o", linestyle="", markersize=10, color=BLUE),
    ]
    fig.legend(handles, [WORDS[k][lang] for k in ("first", "second")], loc="upper left", ncols=2, frameon=False,
               bbox_to_anchor=(0.022, 0.86), handletextpad=0.2)  # fmt: skip
    title(fig, WORDS["halves"][lang], WORDS["halves2"][lang])
    save(fig, "halves", lang)


def draw_runs(runs: list[dict[str, str]], lang: int) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 5.4))
    fig.subplots_adjust(left=0.09, right=0.97, top=0.71, bottom=0.14, wspace=0.28)
    comma = (lambda t: t.replace(".", ",")) if lang else (lambda t: t)
    for ax, task, top, digits in zip(axes, ("same-person", "person-names"), (1.0, 12), (2, 1), strict=True):
        for x, (kind, colour) in enumerate((("invented", ORANGE), ("real", BLUE))):
            error = [
                100 * (1 - float(r["winner_closed"]))
                for r in runs
                if r["task"] == task and r["examples"] == kind
            ]
            spread = np.linspace(-0.12, 0.12, len(error))
            ax.scatter(
                x + spread, sorted(error), s=95, color=colour, edgecolor="white", linewidth=1.5, zorder=3
            )
            mean = statistics.mean(error)
            ax.plot([x - 0.24, x + 0.24], [mean, mean], color=INK, linewidth=2, zorder=2)
            ax.text(x + 0.28, mean, comma(f"{mean:.{digits}f}%"), va="center", fontsize=13, fontweight="bold")
        ax.set(xlim=(-0.5, 1.7), ylim=(0, top))
        ax.set_xticks([0, 1], [WORDS["invented"][lang], WORDS["real"][lang]])
        ax.tick_params(axis="x", colors=INK, length=0)
        ax.tick_params(axis="y", colors=SOFT, length=0)
        ax.yaxis.set_major_formatter(lambda v, _: comma(f"{v:g}%"))
        ax.grid(axis="y", color=GRID)
        ax.set_axisbelow(True)
        ax.spines["left"].set_visible(False)
        ax.set_title(WORDS[task][lang], loc="left", fontsize=14, pad=12)
    title(fig, WORDS["runs"][lang], WORDS["runs2"][lang])
    save(fig, "invented-or-real", lang)


def draw(rounds: dict[str, list[dict[str, float]]], runs: list[dict[str, str]]) -> None:
    groups = by_problem(rounds)
    for lang in (0, 1):
        draw_steps(groups, lang)
        draw_halves(groups, lang)
        draw_runs(runs, lang)
