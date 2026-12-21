"""Tuned LZMA2 for text: pb=0/lp=0 (text is not aligned), try a few lc values, keep the best."""

import lzma

# (literal context bits, position bits) to try; the chosen index is stored in the first byte
SETTINGS = [(3, 0), (4, 0), (2, 0), (3, 2)]


def _filters(lc: int, pb: int) -> list[dict[str, int]]:
    preset = 9 | lzma.PRESET_EXTREME
    return [{"id": lzma.FILTER_LZMA2, "preset": preset, "lc": lc, "lp": 0, "pb": pb, "nice_len": 273}]


def compress(data: bytes) -> bytes:
    candidates = [
        bytes([index]) + lzma.compress(data, format=lzma.FORMAT_RAW, filters=_filters(lc, pb))
        for index, (lc, pb) in enumerate(SETTINGS)
    ]
    return min(candidates, key=len)


def decompress(blob: bytes) -> bytes:
    lc, pb = SETTINGS[blob[0]]
    return lzma.decompress(blob[1:], format=lzma.FORMAT_RAW, filters=_filters(lc, pb))
