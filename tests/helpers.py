import zlib

import httpx

from folia_lyrics.decrypt.krc import KRC_HEADER, KRC_KEY, krc_decrypt
from folia_lyrics.decrypt.qrc import QRC_KEY, qrc_decrypt, _tripledes_crypt, _tripledes_key_setup

# 测试共享工具：KRC/QRC 加密往返 + httpx.MockTransport 客户端工厂。

# 注：tests/ 无 __init__.py，pytest 会把它加入 sys.path，因此 `import helpers` 可用。


def deflate_raw(blob: bytes) -> bytes:
    obj = zlib.compressobj(wbits=-15)
    return obj.compress(blob) + obj.flush()


def krc_encrypt(plain: str) -> bytes:
    """明文 → krc1 头 + XOR 加密 deflate 数据（与 krc_decrypt 互逆）。"""
    compressed = deflate_raw(plain.encode("utf-8"))
    body = bytes(byte ^ KRC_KEY[i % len(KRC_KEY)] for i, byte in enumerate(compressed))
    return KRC_HEADER + body


def qrc_encrypt(plain: str) -> str:
    """明文 → 3DES 加密 hex（与 qrc_decrypt 互逆）。

    qrc_decrypt 按整 8 字节块解密，末块补零只会得到垃圾（截断的密文无法还原）。
    真实 QQ 数据恒为 8 的倍数，这里把明文压缩流先补零到 8 的倍数再加密，保证可还原。
    """
    compressed = zlib.compress(plain.encode("utf-8"))
    padded = compressed + b"\x00" * ((8 - len(compressed) % 8) % 8)
    schedule = _tripledes_key_setup(QRC_KEY, 1)  # ENCRYPT
    encrypted = bytearray()
    for i in range(0, len(padded), 8):
        encrypted += _tripledes_crypt(padded[i : i + 8], schedule)
    return bytes(encrypted).hex()


def qrc_roundtrip_ok(hex_str: str, expected: str) -> bool:
    try:
        return qrc_decrypt(hex_str) == expected
    except Exception:  # noqa: BLE001
        return False


def mock_client(handler) -> httpx.AsyncClient:
    """用 MockTransport 构造 AsyncClient，供各 provider 测试注入。"""
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))
