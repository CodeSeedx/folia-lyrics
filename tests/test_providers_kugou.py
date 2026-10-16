import base64

import httpx

from folia_lyrics.providers.kugou import (
    decode_kugou_downloaded_lyric,
    fetch_kugou_lyrics,
    search_kugou_lyrics,
    sign_params,
)
from folia_lyrics.types import Album, Artist, SongResult
from helpers import krc_encrypt, mock_client

# 移植 kugouLyricProvider.test.ts：album_audio_id 用 provider 身份而非 hash、签名、明文/解密路径。

KG_SONG = SongResult(
    id="8C2F0C043E99779C8910C78E43DBC42A",
    name="挪德卡莱 Nod-Krai",
    artists=[Artist(id=1, name="HOYO-MiX"), Artist(id=2, name="AURORA")],
    album=Album(id=164446399, name="原神-幽暮衬映之月 Outside It Is Growing Dark"),
    duration_ms=239_000,
    kg_hash="8C2F0C043E99779C8910C78E43DBC42A",
    album_audio_id=500617606,
)


def test_sign_params_sorted_md5():
    # 盐 + 排序 key=value + 盐 的 MD5
    params = {"b": "2", "a": "1"}
    import hashlib

    expected = hashlib.md5(("LnT6xpN3khm36zse0QzvmgTZ3waWdRSAa=1b=2LnT6xpN3khm36zse0QzvmgTZ3waWdRSA").encode()).hexdigest()
    assert sign_params(params) == expected


def test_fetch_kugou_lyrics_uses_album_audio_id_and_parses_plain_lrc():
    search_calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        search_calls.append(request.url)
        if "lyrics.kugou.com/v1/search" in str(request.url):
            return httpx.Response(200, json={"candidates": [{"id": "lyric-id", "accesskey": "lyric-key"}]})
        if "lyrics.kugou.com/download" in str(request.url):
            content = base64.b64encode("[00:01.00]测试歌词".encode("utf-8")).decode()
            return httpx.Response(200, json={"content": content, "contenttype": 2})
        raise AssertionError(f"unexpected url {request.url}")

    parsed = __import__("asyncio").run(fetch_kugou_lyrics(KG_SONG, mock_client(handler)))
    assert parsed is not None
    assert parsed.is_word_by_word is False
    assert parsed.lines[0].full_text == "测试歌词"

    search_url = search_calls[0]
    assert search_url.query.decode().find("album_audio_id=500617606") != -1
    assert search_url.query.decode().find("hash=8C2F0C043E99779C8910C78E43DBC42A") != -1


def test_fetch_kugou_lyrics_krc_decrypt_path():
    plain = "[0,1000]<0,300>H<300,300>e<600,400>llo"

    def handler(request: httpx.Request) -> httpx.Response:
        if "lyrics.kugou.com/v1/search" in str(request.url):
            return httpx.Response(200, json={"candidates": [{"id": "lyric-id", "accesskey": "lyric-key"}]})
        if "lyrics.kugou.com/download" in str(request.url):
            content = base64.b64encode(krc_encrypt(plain)).decode()
            return httpx.Response(200, json={"content": content, "contenttype": 1})
        raise AssertionError(f"unexpected url {request.url}")

    parsed = __import__("asyncio").run(fetch_kugou_lyrics(KG_SONG, mock_client(handler)))
    assert parsed is not None
    assert parsed.is_word_by_word is True
    assert parsed.lines[0].full_text == "Hello"


def test_search_kugou_falls_back_to_old_api():
    def handler(request: httpx.Request) -> httpx.Response:
        if "complexsearch.kugou.com" in str(request.url):
            return httpx.Response(500, json={})
        if "mobiles.kugou.com" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "data": {
                        "info": [
                            {
                                "hash": "HASH",
                                "songname": "Song",
                                "singername": "A、B",
                                "album_name": "Album",
                                "duration": 200,
                            }
                        ]
                    }
                },
            )
        raise AssertionError(f"unexpected url {request.url}")

    results = __import__("asyncio").run(search_kugou_lyrics("Song", client=mock_client(handler)))
    assert len(results) == 1
    assert results[0].name == "Song"
    assert [a.name for a in results[0].artists] == ["A", "B"]
    assert results[0].album.name == "Album"
    assert results[0].duration_ms == 200_000


def test_decode_kugou_downloaded_lyric_plain_contenttype():
    text, fmt = decode_kugou_downloaded_lyric("[00:01.00]plain".encode("utf-8"), "2")
    assert text == "[00:01.00]plain"
    assert fmt == "lrc"


def test_decode_kugou_downloaded_lyric_plain_without_krc_header():
    text, fmt = decode_kugou_downloaded_lyric("[00:01.00]plain".encode("utf-8"), "1")
    assert text == "[00:01.00]plain"


def test_decode_kugou_downloaded_lyric_krc():
    text, fmt = decode_kugou_downloaded_lyric(krc_encrypt("[0,1000]<0,300>H<300,300>e<600,400>llo"), "1")
    assert text.startswith("[0,1000]")
    assert fmt == "krc"
