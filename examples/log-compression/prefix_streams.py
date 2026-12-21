"""Generic line transform: split each line into (shared-prefix length with the
previous line) + suffix, store the two streams separately, LZMA2 each.
Format-agnostic, so it should also hold on unseen log formats."""

import lzma
import struct

F = [{"id": lzma.FILTER_LZMA2, "preset": 9 | lzma.PRESET_EXTREME, "lc": 3, "lp": 0, "pb": 0, "nice_len": 273}]


def _z(b):
    return lzma.compress(b, format=lzma.FORMAT_RAW, filters=F)


def _u(b):
    return lzma.decompress(b, format=lzma.FORMAT_RAW, filters=F)


def compress(data: bytes) -> bytes:
    lines = data.split(b"\n")
    prev = b""
    lens = bytearray()
    rest = []
    for ln in lines:
        n = 0
        m = min(len(ln), len(prev), 255)
        while n < m and ln[n] == prev[n]:
            n += 1
        lens.append(n)
        rest.append(ln[n:])
        prev = ln
    a = _z(bytes(lens))
    b = _z(b"\n".join(rest))
    plain = _z(data)
    packed = b"\x01" + struct.pack("<I", len(a)) + a + b
    return packed if len(packed) < len(plain) + 1 else b"\x00" + plain


def decompress(blob: bytes) -> bytes:
    if blob[0] == 0:
        return _u(blob[1:])
    (la,) = struct.unpack("<I", blob[1:5])
    lens = _u(blob[5:5 + la])
    rest = _u(blob[5 + la:]).split(b"\n")
    out = []
    prev = b""
    for n, r in zip(lens, rest):
        ln = prev[:n] + r
        out.append(ln)
        prev = ln
    return b"\n".join(out)
