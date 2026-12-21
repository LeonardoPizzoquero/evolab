import asyncio
import importlib.util
from pathlib import Path

import pytest

from evolab import Archive, evaluate, find_problem, list_problems

PROBLEM = "log-compression"


@pytest.fixture(autouse=True)
def isolated_home(tmp_path_factory, monkeypatch):
    # one data dir for the whole session (generation is the slow part), fresh archive per test
    data_home = tmp_path_factory.getbasetemp() / "evolab-home"
    monkeypatch.setenv("EVOLAB_HOME", str(data_home))
    yield data_home


def _static_check():
    p = find_problem(PROBLEM)
    spec = importlib.util.spec_from_file_location("ev", p.path / "evaluator.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.static_check


def test_problem_is_listed():
    assert PROBLEM in [p.name for p in list_problems()]


def test_baseline_is_valid_and_matches_xz():
    p = find_problem(PROBLEM)
    res = evaluate(p, p.baseline_code)
    assert res.valid, res.feedback
    assert abs(res.metrics["vs_xz9e_pct"]) < 1.0


@pytest.mark.parametrize("src, reason", [
    ("import os\ndef compress(d): return d\ndef decompress(d): return d\n", "import of 'os'"),
    ("def compress(d):\n    open('x','wb')\n    return d\ndef decompress(d): return d\n", "'open'"),
    ("def compress(d): return d.__class__\ndef decompress(d): return d\n", "__class__"),
    ("def compress(d): return d\n", "missing"),
])
def test_static_check_rejects(src, reason):
    msg = _static_check()(src)
    assert msg is not None and reason in msg


def test_state_side_channel_is_caught():
    stash = (
        "_S = {}\n"
        "def compress(d):\n    k = len(d).to_bytes(8, 'big')\n    _S[k] = d\n    return k\n"
        "def decompress(b):\n    return _S.get(b, b'')\n"
    )
    res = evaluate(find_problem(PROBLEM), stash)
    assert not res.valid and "round-trip" in res.feedback


def test_archive_dedupes_and_ranks(tmp_path):
    p = find_problem(PROBLEM)
    arch = Archive(tmp_path / "a.db")
    c1, cached1 = arch.submit(p, p.baseline_code, author="t")
    c2, cached2 = arch.submit(p, p.baseline_code + "\n", author="t")
    assert not cached1 and cached2 and c1.id == c2.id
    assert arch.top(p, 1)[0].id == c1.id
    assert arch.sample_parents(p, 3)[0].id == c1.id


def test_mcp_tools():
    pytest.importorskip("mcp")
    from mcp import Client

    from evolab.mcp_server import mcp

    async def run():
        async with Client(mcp) as client:
            names = {t.name for t in (await client.list_tools()).tools}
            assert {"problems", "problem", "sample_parents", "evaluate", "submit",
                    "leaderboard", "candidate"} <= names
            res = await client.call_tool("problems", {})
            assert PROBLEM in str(res.structured_content)
            res = await client.call_tool("problem", {"name": PROBLEM})
            assert res.structured_content["direction"] == "maximize"

    asyncio.run(run())
