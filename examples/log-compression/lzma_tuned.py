"""Tuned LZMA2 for text: pb=0/lp=0 (text is not aligned), try a few lc values, keep the best."""

import lzma


def _f(lc, pb):
    return [{"id": lzma.FILTER_LZMA2, "preset": 9 | lzma.PRESET_EXTREME, "lc": lc, "lp": 0, "pb": pb, "nice_len": 273}]


OPTS = [(3, 0), (4, 0), (2, 0), (3, 2)]


def compress(data: bytes) -> bytes:
    best = None
    for i, (lc, pb) in enumerate(OPTS):
        out = bytes([i]) + lzma.compress(data, format=lzma.FORMAT_RAW, filters=_f(lc, pb))
        if best is None or len(out) < len(best):
            best = out
    return best


def decompress(blob: bytes) -> bytes:
    lc, pb = OPTS[blob[0]]
    return lzma.decompress(blob[1:], format=lzma.FORMAT_RAW, filters=_f(lc, pb))
