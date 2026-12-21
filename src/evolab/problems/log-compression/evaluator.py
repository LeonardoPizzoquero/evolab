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
from typing import Any

HERE = Path(__file__).parent
WORKER = HERE / "codec_worker.py"

MIN_COMPRESS_MBPS = 0.25
MIN_DECOMPRESS_MBPS = 1.0

ALLOWED_IMPORTS = {
    "zlib", "lzma", "bz2", "struct", "re", "collections", "itertools", "heapq", "math", "array",
    "functools", "operator", "json", "typing", "dataclasses", "bisect", "string", "base64",
    "binascii", "enum", "datetime", "__future__",
}  # fmt: skip
BANNED_NAMES = {
    "open", "exec", "eval", "compile", "__import__", "globals", "locals", "vars", "__builtins__",
    "breakpoint", "input",
}  # fmt: skip
BANNED_ATTRIBUTES = {"open", "FileIO", "system", "popen", "load_module", "exec_module"}
ALLOWED_DUNDERS = {"__init__", "__name__"}
WORKER_TIMEOUT_S = 150


def static_check(source: str) -> str | None:
    """Return why the candidate source is rejected, or None if it passes."""
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return f"syntax error: {exc}"
    for node in ast.walk(tree):
        if isinstance(node, ast.Import | ast.ImportFrom):
            modules = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            for module in modules:
                if module.split(".")[0] not in ALLOWED_IMPORTS:
                    allowed = ", ".join(sorted(ALLOWED_IMPORTS))
                    return f"import of {module!r} is not allowed (allowed: {allowed})"
        elif isinstance(node, ast.Name) and node.id in BANNED_NAMES:
            return f"use of {node.id!r} is not allowed"
        elif isinstance(node, ast.Attribute):
            attr = node.attr
            is_dunder = attr.startswith("__") and attr.endswith("__")
            if attr in BANNED_ATTRIBUTES or (is_dunder and attr not in ALLOWED_DUNDERS):
                return f"attribute access {attr!r} is not allowed"
    defined = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
    missing = {"compress", "decompress"} - defined
    if missing:
        return f"missing top-level function(s): {', '.join(sorted(missing))}"
    return None


def _run_side(
    mode: str, candidate: str, in_dir: Path, out_dir: Path, cwd: Path
) -> tuple[dict[str, float] | None, str]:
    """Run compress or decompress over a folder in its own process; return per-file seconds."""
    cwd.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [sys.executable, "-I", str(WORKER), mode, candidate, str(in_dir), str(out_dir)],
        capture_output=True,
        text=True,
        cwd=cwd,
        timeout=WORKER_TIMEOUT_S,
        check=False,
    )
    for line in proc.stdout.splitlines():
        if line.startswith("TIMES "):
            return json.loads(line.removeprefix("TIMES ")), ""
    return None, f"{mode}() crashed:\n{proc.stderr[-1500:]}"


def _reference_sizes(data_dir: Path, split: str) -> dict[str, int]:
    """Per-file compressed size with xz -9e, cached (trusted code, runs in-process)."""
    cache = data_dir / f"reference_{split}.json"
    if cache.exists():
        sizes: dict[str, int] = json.loads(cache.read_text())
        return sizes
    sizes = {
        path.name: len(lzma.compress(path.read_bytes(), preset=9 | lzma.PRESET_EXTREME))
        for path in sorted((data_dir / split).iterdir())
    }
    cache.write_text(json.dumps(sizes))
    return sizes


def evaluate(candidate: str, data_dir: str, split: str, workdir: str) -> dict[str, Any]:
    data_path, work = Path(data_dir), Path(workdir)
    source = Path(candidate).read_text(encoding="utf-8")
    rejection = static_check(source)
    if rejection:
        return {"valid": False, "feedback": f"static check failed: {rejection}"}

    input_dir = data_path / split
    compressed_dir, restored_dir = work / "compressed", work / "restored"
    compress_times, error = _run_side("compress", candidate, input_dir, compressed_dir, work / "cwd_compress")
    if compress_times is None:
        return {"valid": False, "feedback": error}
    decompress_times, error = _run_side(
        "decompress", candidate, compressed_dir, restored_dir, work / "cwd_decompress"
    )
    if decompress_times is None:
        return {"valid": False, "feedback": error}

    reference = _reference_sizes(data_path, split)
    per_file: dict[str, dict[str, Any]] = {}
    total_original = total_compressed = 0
    for path in sorted(input_dir.iterdir()):
        original = path.read_bytes()
        compressed = (compressed_dir / path.name).read_bytes()
        if (restored_dir / path.name).read_bytes() != original:
            return {
                "valid": False,
                "feedback": f"round-trip mismatch on {path.name}: decompress(compress(x)) != x",
            }
        megabytes = len(original) / 1e6
        per_file[path.name] = {
            "bytes": len(original),
            "compressed": len(compressed),
            "ratio": round(len(original) / max(1, len(compressed)), 4),
            "xz9e_ratio": round(len(original) / reference[path.name], 4),
            "compress_mbps": round(megabytes / max(compress_times[path.name], 1e-9), 2),
            "decompress_mbps": round(megabytes / max(decompress_times[path.name], 1e-9), 2),
        }
        total_original += len(original)
        total_compressed += len(compressed)

    total_mb = total_original / 1e6
    compress_mbps = total_mb / max(sum(compress_times.values()), 1e-9)
    decompress_mbps = total_mb / max(sum(decompress_times.values()), 1e-9)
    code_size = len(zlib.compress(source.encode(), 9))
    score = total_original / (total_compressed + code_size)
    reference_score = total_original / sum(reference.values())
    metrics = {
        "files": per_file,
        "total_bytes": total_original,
        "total_compressed": total_compressed,
        "code_bytes_zlib": code_size,
        "compress_mbps": round(compress_mbps, 2),
        "decompress_mbps": round(decompress_mbps, 2),
        "xz9e_score": round(reference_score, 4),
        "vs_xz9e_pct": round(100 * (score / reference_score - 1), 2),
    }
    if compress_mbps < MIN_COMPRESS_MBPS or decompress_mbps < MIN_DECOMPRESS_MBPS:
        return {
            "valid": False,
            "metrics": metrics,
            "feedback": f"too slow: compress {compress_mbps:.2f} MB/s (min {MIN_COMPRESS_MBPS}), "
            f"decompress {decompress_mbps:.2f} MB/s (min {MIN_DECOMPRESS_MBPS})",
        }
    lines = [
        f"score {score:.4f} ({metrics['vs_xz9e_pct']:+.2f}% vs xz -9e at {reference_score:.4f}); "
        f"code costs {code_size} bytes; speed {compress_mbps:.1f}/{decompress_mbps:.1f} MB/s"
    ]
    lines += [
        f"  {name:<14} ratio {m['ratio']:>8.3f}  (xz -9e {m['xz9e_ratio']:.3f})"
        for name, m in per_file.items()
    ]
    return {"valid": True, "score": round(score, 6), "metrics": metrics, "feedback": "\n".join(lines)}
