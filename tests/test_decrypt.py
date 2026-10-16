import zlib

import pytest

from folia_lyrics.decrypt.common import inflate_deflate
from folia_lyrics.decrypt.krc import KRC_HEADER, KRC_KEY, krc_decrypt
from folia_lyrics.decrypt.qrc import QRC_KEY, qrc_decrypt, _tripledes_crypt, _tripledes_key_setup

# 解密单元测试：压缩三态、KRC/QRC 往返、真实 QQ hex（晴天 97773，见 tests/fixtures/）。

FIXTURE_QQ_HEX = "tests/fixtures/qq_lyric_97773.hex"


def _deflate_raw(blob: bytes) -> bytes:
    obj = zlib.compressobj(wbits=-15)
    return obj.compress(blob) + obj.flush()


def test_inflate_deflate_raw():
    blob = "hello world".encode("utf-8")
    assert inflate_deflate(_deflate_raw(blob)) == blob.decode("utf-8")


def test_inflate_deflate_zlib():
    blob = "hello world".encode("utf-8")
    assert inflate_deflate(zlib.compress(blob)) == blob.decode("utf-8")


def test_inflate_deflate_gzip():
    blob = "hello world".encode("utf-8")
    obj = zlib.compressobj(wbits=31)
    payload = obj.compress(blob) + obj.flush()
    assert inflate_deflate(payload) == blob.decode("utf-8")


def test_inflate_deflate_empty():
    assert inflate_deflate(b"") == ""


def test_inflate_deflate_garbage_raises():
    # 只有无法解析为任何合法 deflate 流的输入才抛错；短垃圾字节可能被当作空流返回
    with pytest.raises((ValueError, UnicodeDecodeError)):
        inflate_deflate(b"\x00\x00\x00\x00\x00" + b"\xff" * 100)


def _krc_encrypt(plain: str) -> bytes:
    compressed = _deflate_raw(plain.encode("utf-8"))
    body = bytes(byte ^ KRC_KEY[i % len(KRC_KEY)] for i, byte in enumerate(compressed))
    return KRC_HEADER + body


def test_krc_roundtrip():
    plain = "[ti:test]\n[0,1000]<0,100>a<100,100>b"
    assert krc_decrypt(_krc_encrypt(plain)) == plain


def test_krc_rejects_too_short():
    with pytest.raises(ValueError):
        krc_decrypt(b"krc1")


def _qrc_encrypt(plain: str) -> str:
    compressed = zlib.compress(plain.encode("utf-8"))
    # 补零到 8 的倍数：qrc_decrypt 按整块解密，末块截断的密文无法还原
    padded = compressed + b"\x00" * ((8 - len(compressed) % 8) % 8)
    schedule = _tripledes_key_setup(QRC_KEY, 1)  # ENCRYPT
    encrypted = bytearray()
    for i in range(0, len(padded), 8):
        encrypted += _tripledes_crypt(padded[i : i + 8], schedule)
    return bytes(encrypted).hex()


def test_qrc_roundtrip():
    plain = "[0,2250]晴(0,160)天(160,160) (320,160)-(480,160) (640,160)周(800,160)杰(960,160)伦(1120,160)"
    assert qrc_decrypt(_qrc_encrypt(plain)) == plain


def test_qrc_decrypt_real_qq_hex():
    """真实 QQ 晴天 hex（97773 快照）：解密后是 QRC XML 且含 [ti: 元数据。"""
    import os

    if not os.path.exists(FIXTURE_QQ_HEX):
        pytest.skip("QQ hex fixture not present")
    with open(FIXTURE_QQ_HEX, encoding="utf-8") as f:
        hex_str = f.read().strip()
    out = qrc_decrypt(hex_str)
    assert "<?xml" in out[:200]
    assert "[ti:" in out or "[0," in out


def test_qrc_decrypt_empty_raises():
    with pytest.raises(ValueError):
        qrc_decrypt("")