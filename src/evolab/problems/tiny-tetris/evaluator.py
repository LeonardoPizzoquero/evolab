"""Evaluator for tiny-tetris: plays the games of a split in Node.js.

Gates: size, words that reach outside the game, legal moves only, CPU per move.
Score (maximize) = mean points per game.
"""

import json
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).parent
MAX_BYTES = 4000
MAX_MS_PER_MOVE = 4.0
PIECES = 500
PROCESSES = 2
TIMEOUT_S = {"dev": 280, "holdout": 3000}
SEED_STEP = 7919  # as in play.js
BANNED = re.compile(
    r"\b(import|require|process|eval|Function|constructor|prototype|__proto__|globalThis|Reflect|Proxy|Date"
    r"|performance|random|fetch|WebAssembly|setTimeout|listOf|legal|player)\b"
)


def static_check(source):
    """Return why the candidate is rejected, or None."""
    size = len(source.encode())
    if size > MAX_BYTES:
        return f"{size} bytes of source (at most {MAX_BYTES})"
    if found := BANNED.search(source):
        return f"use of {found[1]!r} is not allowed"
    if "\\u" in source or "\\x" in source:
        return "escape sequences are not allowed"
    if not re.search(r"\bfunction\s+choose\b|\bchoose\s*=", source):
        return "missing function choose"
    return None


def _play(node, candidate, first, games, timeout):
    command = [
        node,
        str(HERE / "play.js"),
        str(HERE / "engine.js"),
        candidate,
        str(first),
        str(games),
        str(PIECES),
    ]
    proc = subprocess.run(
        command, capture_output=True, text=True, encoding="utf-8", timeout=timeout, check=False
    )
    lines = [line for line in proc.stdout.splitlines() if line.startswith("RESULT ")]
    return json.loads(lines[-1].removeprefix("RESULT ")) if lines else {"error": proc.stderr[-1200:]}


def evaluate(candidate, data_dir, split, workdir):
    rejection = static_check(Path(candidate).read_text(encoding="utf-8"))
    if rejection:
        return {"valid": False, "feedback": f"static check failed: {rejection}"}
    node = shutil.which("node")
    if node is None:
        return {"valid": False, "feedback": "this problem needs Node.js on the PATH"}
    games = json.loads((Path(data_dir) / split / "games.json").read_text(encoding="utf-8"))
    share = games["games"] // PROCESSES
    firsts = [games["first_seed"] + i * share * SEED_STEP for i in range(PROCESSES)]
    with ThreadPoolExecutor(PROCESSES) as pool:
        runs = list(pool.map(lambda f: _play(node, candidate, f, share, TIMEOUT_S[split]), firsts))
    if error := next((r["error"] for r in runs if "error" in r), None):
        return {"valid": False, "feedback": f"the player crashed:\n{error}"}
    results = [g for r in runs for g in r["results"]]
    if illegal := next((g for g in results if g.get("illegal")), None):
        return {"valid": False, "feedback": f"illegal move with piece {illegal['piece']}"}
    moves = sum(g["played"] for g in results)
    ms = sum(r["cpuMs"] for r in runs) / moves
    if ms > MAX_MS_PER_MOVE:
        return {"valid": False, "feedback": f"{ms:.2f} ms of CPU per move (at most {MAX_MS_PER_MOVE:g})"}
    n = len(results)
    scores = sorted(g["score"] for g in results)
    score = sum(scores) / n
    lost = [g["played"] for g in results if g["played"] < PIECES]
    clears = [sum(g["clears"][k] for g in results) / n for k in range(5)]
    lines = [
        f"mean {score:.1f} points per game (worst {scores[0]}, median {scores[n // 2]}, best {scores[-1]})",
        f"per game: {clears[4]:.1f} times four lines, {clears[3]:.1f} three, {clears[2]:.1f} two, "
        f"{clears[1]:.1f} one",
        f"games lost before {PIECES} pieces: {len(lost)} of {n}"
        + (f", after {sum(lost) / len(lost):.0f} pieces on average" if lost else ""),
        f"{ms:.3f} ms of CPU per move",
    ]
    metrics = {"tetrises": round(clears[4], 2), "lost": len(lost), "ms_per_move": round(ms, 4)}
    return {"valid": True, "score": round(score, 2), "metrics": metrics, "feedback": "\n".join(lines)}
