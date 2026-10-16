from __future__ import annotations

from .common import inflate_deflate

KRC_KEY = bytes([64, 71, 97, 119, 94, 50, 116, 71, 81, 54, 49, 45, 206, 210, 110, 105])
KRC_HEADER = b"krc1"


def krc_decrypt(encrypted_bytes: bytes | bytearray) -> str:
    """酷狗 KRC 解密：跳过 4 字节 krc1 头，静态 XOR key 循环，再 inflate。"""
    data = bytes(encrypted_bytes)
    if len(data) <= 4:
        raise ValueError("Invalid KRC data: too short")

    body = data[4:]
    decrypted = bytes(byte ^ KRC_KEY[i % len(KRC_KEY)] for i, byte in enumerate(body))
    return inflate_deflate(decrypted)
