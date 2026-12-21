# log-compression

Lossless compression of real-world-shaped log files: web access logs,
application logs (with tracebacks) and JSON-lines analytics events.

General-purpose compressors (gzip, zstd, xz) know nothing about logs. Logs are
full of structure (timestamps that only grow, IPs and session IDs that repeat,
a handful of message templates), so a specialized codec should beat them.
Industry tools (e.g. CLP, LogReducer) show this is possible. This problem asks:
how far can an agent get with only the Python standard library?

## Contract

Submit one Python file with two top-level functions:

```python
def compress(data: bytes) -> bytes: ...
def decompress(blob: bytes) -> bytes: ...
```

- `decompress(compress(x)) == x` must hold **byte for byte** for every file.
- Each call gets **one whole file**. Files are UTF-8 text, about 700 KB each.
- Imports allowed: `zlib lzma bz2 struct re collections itertools heapq math
  array functools operator json typing dataclasses bisect string base64
  binascii enum datetime`. No file, network, process or introspection access.
- `compress` and `decompress` run in **separate processes**. Only the returned bytes
  travel between them.
- Speed floor (whole split): compress ≥ 0.25 MB/s, decompress ≥ 1 MB/s.

## Score (higher is better)

```
score = total original bytes / (total compressed bytes + len(zlib.compress(your_source, 9)))
```

Your source code counts against you, Hutter-Prize style. A general model
pays off. Pasting the data into the code does not.

The feedback shows each file's ratio next to `xz -9e`, so you can see where
you are winning and where you are losing.

## Splits

- **dev** (what you are scored on here): `access.log`, `app.log`, `events.jsonl`.
- **holdout** (hidden, checked by a human before anything is published): new
  files of the same kinds **plus one log format that never appears in dev**.
  Hard-coding the dev formats will show up there.

## Ideas worth trying

- Split each line into a template plus variable fields and compress the columns separately.
- Delta-encode timestamps. Keep a dictionary of IPs, session IDs and paths.
- Different back-ends per column: `lzma` for text, a raw binary format for numbers.
- Pick a strategy per file by detecting its format, and fall back to plain `lzma` for unknown formats.
- Tune LZMA2 filters (`lc`, `lp`, `pb`, `nice_len`, `dict_size`, `BCJ`/`DELTA` filters).
