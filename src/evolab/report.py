"""Visual report of a run: one self-contained HTML page (or SVG chart), live or finished.

The page needs no server, script or network access. While a run is live it reloads itself, so
it can stay open in a browser next to the loop.
"""

from __future__ import annotations

import math
import os
import re
import time
from collections.abc import Sequence
from dataclasses import dataclass
from html import escape
from pathlib import Path
from typing import Any

from evolab.archive import Candidate
from evolab.problem import Problem

REFRESH_S = 10
MAX_TABLE_ROWS = 30
KIND = re.compile(r"^\[(\w+)\s*\]\s*")

STYLE = """
.ev{--bg:#fff;--ink:#22252b;--muted:#5b616b;--grid:#e4e6e9;--dot:#9aa0a8;--best:#12805c}
@media (prefers-color-scheme:dark){
.ev{--bg:#17191d;--ink:#eceef1;--muted:#a3a9b3;--grid:#30343b;--dot:#7d838c;--best:#3ecf9a}}
.ev text{font:14px system-ui,"Segoe UI",sans-serif;fill:var(--muted)}
.ev .strong{fill:var(--best);font-weight:600;font-size:16px}
.ev .bg{fill:var(--bg)}.ev .grid{stroke:var(--grid)}.ev .line{fill:none;stroke:var(--best);stroke-width:2.5}
.ev .rec{fill:var(--best)}.ev .dot{fill:var(--dot)}.ev .off{fill:none;stroke:var(--dot);stroke-width:1.5}
.ev .bad{stroke:var(--dot);stroke-width:1.5;fill:none}
"""

PAGE_STYLE = """
:root{color-scheme:light dark}
body.ev{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 system-ui,"Segoe UI",sans-serif}
main{max-width:760px;margin:0 auto;padding:28px 18px 48px}
h1{font-size:26px;line-height:1.25;margin:0 0 4px}h2{font-size:18px;margin:32px 0 8px}
p{margin:0 0 10px}.muted{color:var(--muted)}.big{font-size:20px;margin-top:18px}
.big b{color:var(--best)}svg{width:100%;height:auto;display:block}.narrow{display:none}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:15px}
th,td{text-align:left;padding:7px 14px 7px 0;border-bottom:1px solid var(--grid);vertical-align:top}
th{color:var(--muted);font-weight:500}.num{font-variant-numeric:tabular-nums;white-space:nowrap}
td:last-child{overflow-wrap:anywhere}
@media (max-width:560px){.wide{display:none}.narrow{display:block}h1{font-size:22px}.big{font-size:18px}
th{display:none}tr{display:flex;flex-wrap:wrap;padding:8px 0;border-bottom:1px solid var(--grid)}
td{border:0;padding:0 14px 2px 0}td:last-child{flex-basis:100%;color:var(--muted)}}
"""


@dataclass(frozen=True)
class LiveStatus:
    """Progress of a run that is still going."""

    done: int
    total: int


@dataclass(frozen=True)
class Point:
    """One candidate in the order it was tried (1, 2, 3, ...)."""

    position: int
    candidate: Candidate
    best: float | None  # best score so far, this candidate included
    is_record: bool


def number(value: float) -> str:
    """A score with enough digits to compare, and no more: 0.96123, 13.541, 12,345."""
    if abs(value) >= 1000:
        return f"{value:,.0f}"
    if 0 < abs(value) < 0.001:
        return f"{value:.3g}"
    digits = 5 if abs(value) < 10 else 3
    return f"{value:.{digits}f}".rstrip("0").rstrip(".")


def timeline(problem: Problem, candidates: Sequence[Candidate]) -> list[Point]:
    points = []
    best: float | None = None
    for position, candidate in enumerate(candidates, start=1):
        score = candidate.score if candidate.valid else None
        is_record = score is not None and (best is None or problem.better(score, best))
        if is_record:
            best = score
        points.append(Point(position, candidate, best, is_record))
    return points


def lineage(candidates: Sequence[Candidate], cid: int) -> list[Candidate]:
    """The candidate and its ancestors, oldest first (first parent of each generation)."""
    by_id = {c.id: c for c in candidates}
    chain: list[Candidate] = []
    current = by_id.get(cid)
    while current is not None and current not in chain:
        chain.append(current)
        current = by_id.get(current.parent_id) if current.parent_id is not None else None
    return chain[::-1]


def split_note(note: str) -> tuple[str, str]:
    """("refine", "what changed") from the notes `evolve` writes; kind is "" for other notes."""
    match = KIND.match(note)
    if match is None:
        return "", note
    text = note[match.end() :]
    return match[1], KIND.sub("", text)  # some agents repeat the tag


def _axis_range(points: Sequence[Point], maximize: bool) -> tuple[float, float]:
    """Cover every record and most candidates; far worse ones are drawn at the edge, so that a
    single terrible score does not flatten the chart."""
    scores = sorted(p.candidate.score for p in points if p.candidate.valid and p.candidate.score is not None)
    records = [p.best for p in points if p.is_record and p.best is not None]
    if not maximize:
        scores.reverse()
    worst = scores[len(scores) // 10]
    low, high = min([worst, *records]), max([worst, *records])
    pad = (high - low) * 0.08 or max(abs(high) * 0.01, 1e-6)
    return low - pad, high + pad


def _ticks(low: float, high: float, count: int = 5) -> list[float]:
    raw = (high - low) / count
    power = 10 ** math.floor(math.log10(raw))
    step = next(m * power for m in (1, 2, 2.5, 5, 10) if m * power >= raw)
    first = math.ceil(low / step)
    return [k * step for k in range(first, math.floor(high / step) + 1)]


def _tooltip(point: Point) -> str:
    c = point.candidate
    outcome = f"score {number(c.score)}" if c.valid and c.score is not None else "invalid"
    return f"<title>{escape(f'#{c.id}: {outcome}. {c.note}')}</title>"


def render_svg(problem: Problem, candidates: Sequence[Candidate], width: int = 720, height: int = 400) -> str:
    """Score of every candidate, and the best so far as a step line."""
    points = timeline(problem, candidates)
    records = [p for p in points if p.is_record and p.best is not None]
    head = (
        f'<svg xmlns="http://www.w3.org/2000/svg" class="ev" viewBox="0 0 {width} {height}" role="img">'
        f"<title>{escape(problem.name)}: dev score of each candidate</title><style>{STYLE}</style>"
        f'<rect class="bg" width="{width}" height="{height}"/>'
    )
    if not records:
        middle = f'<text x="{width / 2}" y="{height / 2}" text-anchor="middle">No valid candidate yet</text>'
        return f"{head}{middle}</svg>"
    maximize = problem.direction == "maximize"
    low, high = _axis_range(points, maximize)
    left, right, top, bottom = 72, width - 18, 34, height - 84

    def x(position: int) -> float:
        return left + (right - left) * (position - 0.5) / len(points)

    def y(score: float) -> float:
        return bottom - (bottom - top) * (min(max(score, low), high) - low) / (high - low)

    out = [head]
    for tick in _ticks(low, high):
        out.append(f'<line class="grid" x1="{left}" x2="{right}" y1="{y(tick):.1f}" y2="{y(tick):.1f}"/>')
        out.append(f'<text x="{left - 8}" y="{y(tick) + 5:.1f}" text-anchor="end">{number(tick)}</text>')
    path = f"M{x(records[0].position):.1f} {y(records[0].best or 0):.1f}"
    for record in records[1:]:
        path += f"H{x(record.position):.1f}V{y(record.best or 0):.1f}"
    out.append(f'<path class="line" d="{path}H{right}"/>')
    invalid = outside = 0
    for p in points:
        score = p.candidate.score
        cx = x(p.position)
        if not p.candidate.valid or score is None:
            invalid += 1
            out.append(f'<path class="bad" d="M{cx - 4:.1f} {bottom + 8}l8 8m0 -8l-8 8">{_tooltip(p)}</path>')
        elif low <= score <= high:
            mark = 'class="rec" r="5"' if p.is_record else 'class="dot" r="3.5"'
            out.append(f'<circle {mark} cx="{cx:.1f}" cy="{y(score):.1f}">{_tooltip(p)}</circle>')
        else:
            outside += 1
            out.append(
                f'<circle class="off" cx="{cx:.1f}" cy="{y(score):.1f}" r="3.5">{_tooltip(p)}</circle>'
            )
    best = records[-1].best or 0
    label_y = y(best) - 12 if maximize else y(best) + 24
    out.append(f'<text class="strong" x="{right}" y="{label_y:.1f}" text-anchor="end">{number(best)}</text>')
    for position in sorted({1, len(points)} | {round(len(points) * k / 4) for k in (1, 2, 3)} - {0}):
        out.append(f'<text x="{x(position):.1f}" y="{bottom + 36}" text-anchor="middle">{position}</text>')
    out.append(_legend(left, height - 20, invalid, outside))
    return "".join(out) + "</svg>"


def _legend(x: float, y: float, invalid: int, outside: int) -> str:
    entries = [('<circle class="rec" cx="{x}" cy="{y}" r="5"/>', "new best")]
    entries.append(('<circle class="dot" cx="{x}" cy="{y}" r="3.5"/>', "not better"))
    if outside:
        entries.append(('<circle class="off" cx="{x}" cy="{y}" r="3.5"/>', f"far worse ({outside})"))
    if invalid:
        entries.append(('<path class="bad" d="M{x} {y}m-4 -4l8 8m0 -8l-8 8"/>', f"invalid ({invalid})"))
    out = []
    for mark, label in entries:
        out.append(mark.format(x=x + 5, y=y - 5) + f'<text x="{x + 15}" y="{y}">{label}</text>')
        x += 30 + 7.1 * len(label)
    return "".join(out)


def _status(live: LiveStatus | None, watch: bool) -> str:
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    progress = f"Running: {live.done} of {live.total} generations done. " if live else ""
    reloads = "; this page reloads itself" if live or watch else ""
    return f"{progress}Updated {now}{reloads}."


def _row(candidate: Candidate, gain: str = "") -> str:
    kind, text = split_note(candidate.note)
    score = number(candidate.score) if candidate.score is not None else "-"
    cells = [f"#{candidate.id}", score, gain, kind or candidate.author]
    numeric = "".join(f'<td class="num">{escape(cell)}</td>' for cell in cells)
    return f"<tr>{numeric}<td>{escape(text)}</td></tr>"


def _table(rows: Sequence[str]) -> str:
    header = "<tr><th>id</th><th>score</th><th>change</th><th>step</th><th>what changed</th></tr>"
    return f'<div class="scroll"><table>{header}{"".join(rows)}</table></div>'


def _change(before: Candidate | None, after: Candidate) -> str:
    if before is None or before.score is None or after.score is None:
        return ""
    digits = 5 if abs(after.score) < 10 else 3 if abs(after.score) < 1000 else 0
    return f"{after.score - before.score:+,.{digits}f}"


def _holdout_sentence(best: Candidate) -> str:
    if best.holdout is None:
        return (
            "These are dev scores, which the agents optimise for. Only the hidden holdout tells "
            f"whether the gain is real: <code>evolab validate {best.id}</code>."
        )
    return f"On the hidden holdout, #{best.id} scores <b>{number(best.holdout)}</b>."


def render_html(
    problem: Problem, candidates: Sequence[Candidate], live: LiveStatus | None = None, watch: bool = False
) -> str:
    """The whole report as one page. It reloads itself while the run is live or watched."""
    points = timeline(problem, candidates)
    records = [p.candidate for p in points if p.is_record]
    refresh = f'<meta http-equiv="refresh" content="{REFRESH_S}">' if live or watch else ""
    body = [f'<h1>{escape(problem.title)}</h1><p class="muted">{escape(_status(live, watch))}</p>']
    if records:
        first, best = records[0], records[-1]
        invalid = sum(not c.valid for c in candidates)
        tried = f"{len(candidates)} candidate{'s' if len(candidates) != 1 else ''} tried"
        body.append(
            f'<p class="big">Best score <b>{number(best.score or 0)}</b>, from {number(first.score or 0)} '
            f"at the start: {tried}, {len(records) - 1} improved on the best, {invalid} invalid.</p>"
            f"<p>{'Higher' if problem.direction == 'maximize' else 'Lower'} is better. "
            f"{_holdout_sentence(best)}</p>"
        )
    body.append(f'<div class="wide">{render_svg(problem, candidates)}</div>')
    body.append(f'<div class="narrow">{render_svg(problem, candidates, 400, 400)}</div>')
    if len(records) > 1:
        rows = [_row(c, _change(b, c)) for b, c in zip([None, *records], records, strict=False)][::-1]
        shown = rows[:MAX_TABLE_ROWS]
        more = f", latest {len(shown)} of {len(rows)}" if len(rows) > len(shown) else ", latest first"
        body.append(f"<h2>New bests{more}</h2>{_table(shown)}")
        chain = lineage(candidates, records[-1].id)
        steps = [_row(c, _change(b, c)) for b, c in zip([None, *chain], chain, strict=False)]
        body.append(f"<h2>How #{records[-1].id} came to be, oldest first</h2>{_table(steps)}")
    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width,initial-scale=1">{refresh}'
        f"<title>{escape(problem.name)}, evolab report</title><style>{STYLE}{PAGE_STYLE}</style></head>"
        f'<body class="ev"><main>{"".join(body)}</main></body></html>\n'
    )


def write_report(
    path: Path,
    problem: Problem,
    candidates: Sequence[Candidate],
    live: LiveStatus | None = None,
    watch: bool = False,
) -> None:
    """Write an .svg chart or an .html page, replacing the file in one step so that a browser
    never reads half a page."""
    if path.suffix.lower() == ".svg":
        text = render_svg(problem, candidates) + "\n"
    else:
        text = render_html(problem, candidates, live, watch)
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        partial.write_text(text, encoding="utf-8")
        partial.replace(path)
    finally:
        partial.unlink(missing_ok=True)


def report_data(problem: Problem, candidates: Sequence[Candidate]) -> dict[str, Any]:
    """The same report for machines."""
    points = timeline(problem, candidates)
    records = [p for p in points if p.is_record]
    return {
        "problem": problem.name,
        "direction": problem.direction,
        "candidates": len(candidates),
        "invalid": sum(not c.valid for c in candidates),
        "best": records[-1].candidate.summary() if records else None,
        "records": [
            {"position": p.position, "id": p.candidate.id, "score": p.best, "note": p.candidate.note}
            for p in records
        ],
        "best_lineage": [c.id for c in lineage(candidates, records[-1].candidate.id)] if records else [],
    }
