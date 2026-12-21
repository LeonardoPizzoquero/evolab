"""Evaluator for log-compression.

Gates (any failure => invalid, score 0):
  1. static check: only allow-listed stdlib imports, no file/exec/introspection escapes
  2. compress() runs in one process, decompress() in another, each in its own empty cwd
  3. every file must round-trip byte-for-byte
  4. throughput floors (see MIN_*_MBPS)

Score = total original bytes / (total compressed bytes + zlib-compressed size of the code)
Counting the code (Hutter-Prize style) means pasting the dev data into the
source as a dictionary does not pay off, while a small, general model does.
"""

from __future__ import annotations

import ast
import json
import lzma
import subprocess
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).parent
WORKER = HERE / "codec_worker.py"

MIN_COMPRESS_MBPS = 0.25
MIN_DECOMPRESS_MBPS = 1.0

ALLOWED_IMPORTS = {
    "zlib", "lzma", "bz2", "struct", "re", "collections", "itertools", "heapq", "math",
    "array", "functools", "operator", "json", "typing", "dataclasses", "bisect", "string",
    "base64", "binascii", "enum", "datetime", "__future__",
}
BANNED_NAMES = {"open", "exec", "eval", "compile", "__import__", "globals", "locals", "vars",
                "__builtins__", "breakpoint", "input", "memoryview_hack"}
BANNED_ATTRS = {"open", "FileIO", "system", "popen", "load_module", "exec_module"}


def static_check(source: str) -> str | None:
    try:
        tree = ast.parse(source)
    except SyntaxError as e:
        return f"syntax error: {e}"
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            mods = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            for m in mods:
                if m.split(".")[0] not in ALLOWED_IMPORTS:
                    return f"import of {m!r} is not allowed (allowed: {', '.join(sorted(ALLOWED_IMPORTS))})"
        elif isinstance(node, ast.Name) and node.id in BANNED_NAMES:
            return f"use of {node.id!r} is not allowed"
        elif isinstance(node, ast.Attribute):
            a = node.attr
            if a in BANNED_ATTRS or (a.startswith("__") and a.endswith("__") and a not in {"__init__", "__name__"}):
                return f"attribute access {a!r} is not allowed"
    names = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
    missing = {"compress", "decompress"} - names
    if missing:
        return f"missing top-level function(s): {', '.join(sorted(missing))}"
    return None


def _run(mode: str, candidate: str, in_dir: Path, out_dir: Path, cwd: Path) -> tuple[dict | None, str]:
    cwd.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [sys.executable, "-I", str(WORKER), mode, candidate, str(in_dir), str(out_dir)],
        capture_output=True, text=True, cwd=cwd, timeout=150,
    )
    for line in proc.stdout.splitlines():
        if line.startswith("TIMES "):
            return json.loads(line[6:]), ""
    return None, f"{mode}() crashed:\n{proc.stderr[-1500:]}"


def _reference(data_dir: Path, split: str) -> dict:
    """Per-file compressed size with xz -9e, cached (trusted code, runs in-process)."""
    cache = data_dir / f"reference_{split}.json"
    if cache.exists():
        return json.loads(cache.read_text())
    ref = {}
    for f in sorted((data_dir / split).iterdir()):
        ref[f.name] = len(lzma.compress(f.read_bytes(), preset=9 | lzma.PRESET_EXTREME))
    cache.write_text(json.dumps(ref))
    return ref


def evaluate(candidate: str, data_dir: str, split: str, workdir: str) -> dict:
    data_dir, work = Path(data_dir), Path(workdir)
    source = Path(candidate).read_text(encoding="utf-8")
    problem = static_check(source)
    if problem:
        return {"valid": False, "feedback": f"static check failed: {problem}"}

    in_dir = data_dir / split
    comp_dir, rest_dir = work / "compressed", work / "restored"
    t_c, err = _run("compress", candidate, in_dir, comp_dir, work / "cwd_c")
    if t_c is None:
        return {"valid": False, "feedback": err}
    t_d, err = _run("decompress", candidate, comp_dir, rest_dir, work / "cwd_d")
    if t_d is None:
        return {"valid": False, "feedback": err}

    ref = _reference(data_dir, split)
    per_file, tot_orig, tot_comp = {}, 0, 0
    for f in sorted(in_dir.iterdir()):
        orig = f.read_bytes()
        comp = (comp_dir / f.name).read_bytes()
        if (rest_dir / f.name).read_bytes() != orig:
            return {"valid": False, "feedback": f"round-trip mismatch on {f.name}: decompress(compress(x)) != x"}
        mb = len(orig) / 1e6
        per_file[f.name] = {
            "bytes": len(orig),
            "compressed": len(comp),
            "ratio": round(len(orig) / max(1, len(comp)), 4),
            "xz9e_ratio": round(len(orig) / ref[f.name], 4),
            "compress_mbps": round(mb / max(t_c[f.name], 1e-9), 2),
            "decompress_mbps": round(mb / max(t_d[f.name], 1e-9), 2),
        }
        tot_orig += len(orig)
        tot_comp += len(comp)

    total_mb = tot_orig / 1e6
    c_mbps = total_mb / max(sum(t_c.values()), 1e-9)
    d_mbps = total_mb / max(sum(t_d.values()), 1e-9)
    code_size = len(zlib.compress(source.encode(), 9))
    score = tot_orig / (tot_comp + code_size)
    ref_score = tot_orig / sum(ref.values())
    metrics = {
        "files": per_file, "total_bytes": tot_orig, "total_compressed": tot_comp,
        "code_bytes_zlib": code_size, "compress_mbps": round(c_mbps, 2),
        "decompress_mbps": round(d_mbps, 2), "xz9e_score": round(ref_score, 4),
        "vs_xz9e_pct": round(100 * (score / ref_score - 1), 2),
    }
    if c_mbps < MIN_COMPRESS_MBPS or d_mbps < MIN_DECOMPRESS_MBPS:
        return {"valid": False, "metrics": metrics,
                "feedback": f"too slow: compress {c_mbps:.2f} MB/s (min {MIN_COMPRESS_MBPS}), "
                            f"decompress {d_mbps:.2f} MB/s (min {MIN_DECOMPRESS_MBPS})"}
    lines = [f"score {score:.4f} ({metrics['vs_xz9e_pct']:+.2f}% vs xz -9e at {ref_score:.4f}); "
             f"code costs {code_size} bytes; speed {c_mbps:.1f}/{d_mbps:.1f} MB/s"]
    for name, m in per_file.items():
        lines.append(f"  {name:<14} ratio {m['ratio']:>8.3f}  (xz -9e {m['xz9e_ratio']:.3f})")
    return {"valid": True, "score": round(score, 6), "metrics": metrics, "feedback": "\n".join(lines)}
