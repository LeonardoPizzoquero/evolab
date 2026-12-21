"""Generic line transform: split each line into (shared-prefix length with the
previous line) + suffix, store the two streams separately, LZMA2 each.
Format-agnostic, so it also holds on unseen log formats."""

import lzma
import struct

FILTERS = [
    {"id": lzma.FILTER_LZMA2, "preset": 9 | lzma.PRESET_EXTREME, "lc": 3, "lp": 0, "pb": 0, "nice_len": 273}
]
MAX_PREFIX = 255  # prefix lengths are stored as single bytes


def _pack(data: bytes) -> bytes:
    return lzma.compress(data, format=lzma.FORMAT_RAW, filters=FILTERS)


def _unpack(blob: bytes) -> bytes:
    return lzma.decompress(blob, format=lzma.FORMAT_RAW, filters=FILTERS)


def compress(data: bytes) -> bytes:
    prefix_lengths = bytearray()
    suffixes = []
    previous = b""
    for line in data.split(b"\n"):
        limit = min(len(line), len(previous), MAX_PREFIX)
        shared = 0
        while shared < limit and line[shared] == previous[shared]:
            shared += 1
        prefix_lengths.append(shared)
        suffixes.append(line[shared:])
        previous = line
    prefixes_blob = _pack(bytes(prefix_lengths))
    streams = b"\x01" + struct.pack("<I", len(prefixes_blob)) + prefixes_blob + _pack(b"\n".join(suffixes))
    plain = b"\x00" + _pack(data)
    return streams if len(streams) < len(plain) else plain


def decompress(blob: bytes) -> bytes:
    if blob[0] == 0:
        return _unpack(blob[1:])
    (prefixes_size,) = struct.unpack("<I", blob[1:5])
    prefix_lengths = _unpack(blob[5 : 5 + prefixes_size])
    suffixes = _unpack(blob[5 + prefixes_size :]).split(b"\n")
    lines = []
    previous = b""
    for shared, suffix in zip(prefix_lengths, suffixes, strict=True):
        line = previous[:shared] + suffix
        lines.append(line)
        previous = line
    return b"\n".join(lines)
