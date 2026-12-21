import json
import xml.etree.ElementTree as ET
from dataclasses import replace
from pathlib import Path

import pytest

from evolab import Problem
from evolab.archive import Archive, Candidate
from evolab.cli import main
from evolab.report import (
    LiveStatus,
    lineage,
    number,
    render_html,
    render_svg,
    report_data,
    split_note,
    timeline,
    write_report,
)

SVG = "{http://www.w3.org/2000/svg}"


def make(cid: int, score: float | None, parent: int | None = None, note: str = "") -> Candidate:
    return Candidate(cid, "toy", parent, "x", score is not None, score, {}, "", None, "me", note, 0.0)


RUN = [
    make(1, 10.0, None, "baseline"),
    make(4, 12.0, 1, "[refine] better"),
    make(5, None, 4, "[explore] broken"),
    make(6, 11.0, 4, "[combine] meh"),
    make(9, 13.0, 4, "[simplify] [simplify] shorter"),
]


def circles(svg: str, kind: str) -> int:
    return sum(c.get("class") == kind for c in ET.fromstring(svg).iter(f"{SVG}circle"))


def test_timeline_tracks_records_in_both_directions(toy_problem: Problem) -> None:
    assert [p.candidate.id for p in timeline(toy_problem, RUN) if p.is_record] == [1, 4, 9]
    lower = replace(toy_problem, direction="minimize")
    assert [
        p.candidate.id for p in timeline(lower, [make(1, 5.0), make(2, 4.0), make(3, 4.5)]) if p.is_record
    ] == [1, 2]


def test_a_tie_is_not_a_record(toy_problem: Problem) -> None:
    assert [p.is_record for p in timeline(toy_problem, [make(1, 5.0), make(2, 5.0)])] == [True, False]


def test_lineage_follows_parents_and_survives_gaps_and_cycles() -> None:
    assert [c.id for c in lineage(RUN, 9)] == [1, 4, 9]
    assert [c.id for c in lineage([make(3, 1.0, 2)], 3)] == [3]
    assert [c.id for c in lineage([make(1, 1.0, 2), make(2, 1.0, 1)], 1)] == [2, 1]


def test_numbers_and_notes() -> None:
    assert [number(v) for v in (0.961234, 13.5, 12345.6, 1.0, 0.0)] == ["0.96123", "13.5", "12,346", "1", "0"]
    assert split_note("[simplify] [simplify] shorter") == ("simplify", "shorter")
    assert split_note("delta timestamps") == ("", "delta timestamps")


def test_svg_draws_every_candidate(toy_problem: Problem) -> None:
    svg = render_svg(toy_problem, RUN)
    assert circles(svg, "rec") == 3 + 1  # three records and the legend
    assert circles(svg, "dot") == 1 + 1
    assert "invalid (1)" in svg


def test_a_terrible_score_does_not_flatten_the_chart(toy_problem: Problem) -> None:
    good = [make(i, 0.9 + i / 1000) for i in range(1, 30)]
    svg = render_svg(toy_problem, [*good, make(99, -5000.0)])
    assert "far worse (1)" in svg
    heights = [
        float(c.get("cy", "0")) for c in ET.fromstring(svg).iter(f"{SVG}circle") if c.get("class") == "rec"
    ]
    assert max(heights[:-1]) - min(heights[:-1]) > 150


@pytest.mark.parametrize(
    "scores", [[], [None], [5.0], [0.0], [5.0, 5.0], [-3.0, -2.0], [1e9, 2e9], [1e-7, 2e-7]]
)
@pytest.mark.parametrize("direction", ["maximize", "minimize"])
def test_any_archive_can_be_drawn(toy_problem: Problem, scores: list[float | None], direction: str) -> None:
    problem = replace(toy_problem, direction=direction)
    run = [make(i, s) for i, s in enumerate(scores, start=1)]
    ET.fromstring(render_svg(problem, run))
    assert "</html>" in render_html(problem, run)


def test_notes_from_agents_are_escaped(toy_problem: Problem) -> None:
    evil = [make(1, 1.0), make(2, 2.0, 1, '[refine] <script>alert("x")</script>')]
    page = render_html(toy_problem, evil)
    assert "<script" not in page
    assert "&lt;script&gt;" in page


def test_small_gains_are_readable(toy_problem: Problem) -> None:
    page = render_html(toy_problem, [make(1, 0.99582), make(2, 0.995851, 1)])
    assert "+0.00003" in page
    assert "e-05" not in page


def test_only_a_live_page_reloads(toy_problem: Problem) -> None:
    live = render_html(toy_problem, RUN, LiveStatus(3, 8))
    assert "3 of 8 generations" in live
    assert 'http-equiv="refresh"' in live
    assert 'http-equiv="refresh"' in render_html(toy_problem, RUN, watch=True)
    assert "refresh" not in render_html(toy_problem, RUN)


def test_the_page_says_whether_the_best_was_validated(toy_problem: Problem) -> None:
    assert "evolab validate 9" in render_html(toy_problem, RUN)
    validated = [*RUN[:-1], replace(RUN[-1], holdout=12.5)]
    page = render_html(toy_problem, validated)
    assert "On the hidden holdout, #9 scores <b>12.5</b>" in page


def test_write_report_replaces_the_file(toy_problem: Problem, tmp_path: Path) -> None:
    path = tmp_path / "new" / "chart.svg"
    write_report(path, toy_problem, RUN[:1])
    write_report(path, toy_problem, RUN)
    ET.fromstring(path.read_text(encoding="utf-8"))
    assert [p.name for p in path.parent.iterdir()] == ["chart.svg"]
    assert report_data(toy_problem, RUN)["best_lineage"] == [1, 4, 9]


def test_cli_report(toy_problem: Problem, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    archive = Archive()
    archive.submit(toy_problem, "def f(x):\n    return 1\n", note="first")
    archive.submit(toy_problem, "g = 1\n", note="broken")
    archive.close()
    out = tmp_path / "r.html"
    assert main(["report", toy_problem.name, "-o", str(out), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert (data["candidates"], data["invalid"], data["file"]) == (2, 1, str(out.resolve()))
    assert "Best score" in out.read_text(encoding="utf-8")
    assert main(["report", toy_problem.name, "-o", str(tmp_path / "r.pdf")]) == 2


def test_cli_report_watch_ends_with_a_still_page(
    toy_problem: Problem, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened: list[str] = []
    ticks = iter([None])

    def sleep(_: float) -> None:
        if next(ticks, "stop") == "stop":
            raise KeyboardInterrupt

    monkeypatch.setattr("evolab.cli.time.sleep", sleep)
    monkeypatch.setattr("evolab.cli.webbrowser.open", lambda url: opened.append(url) or True)
    out = tmp_path / "r.html"
    assert main(["report", toy_problem.name, "-o", str(out), "--watch", "--open"]) == 0
    assert opened == [out.resolve().as_uri()]
    assert "refresh" not in out.read_text(encoding="utf-8")
