from __future__ import annotations

import zlib


def inflate_deflate(data: bytes) -> str:
    """JS DecompressionStream('deflate') 实际可能是 raw DEFLATE / zlib / gzip，逐个尝试。"""
    if not data:
        return ""
    for wbits in (-15, 15, 47):
        try:
            return zlib.decompressobj(wbits).decompress(data).decode("utf-8")
        except zlib.error:
            continue
    raise ValueError("deflate decode failed")
