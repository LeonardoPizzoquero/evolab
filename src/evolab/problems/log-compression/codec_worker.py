"""Runs ONE side of the codec in its own process.

python -I codec_worker.py compress   CANDIDATE IN_DIR OUT_DIR
python -I codec_worker.py decompress CANDIDATE IN_DIR OUT_DIR

Compression and decompression never share a process, so nothing but the
compressed bytes can travel from one to the other.
"""

import importlib.util
import json
import sys
import time
from pathlib import Path


def main() -> None:
    mode, candidate, in_dir, out_dir = sys.argv[1:5]
    spec = importlib.util.spec_from_file_location("candidate", candidate)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    fn = getattr(mod, mode)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    times = {}
    for f in sorted(Path(in_dir).iterdir()):
        data = f.read_bytes()
        t0 = time.perf_counter()
        result = fn(data)
        times[f.name] = time.perf_counter() - t0
        if not isinstance(result, (bytes, bytearray)):
            raise TypeError(f"{mode}() must return bytes, got {type(result).__name__}")
        (out / f.name).write_bytes(bytes(result))
    print("TIMES " + json.dumps(times), flush=True)


if __name__ == "__main__":
    main()
