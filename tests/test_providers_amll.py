import httpx

from folia_lyrics.providers.amll import (
    build_amll_api_lyrics_url,
    fetch_amll_lyrics_by_id,
    get_amll_api_data,
)
from folia_lyrics.types import Album, Artist, SongResult
from helpers import mock_client

# 移植 amllDbProvider.test.ts 语义：URL 构造、404/429 → None、TTML 解析、平台 ID 探测。

AMLL_TTML = (
    '<tt xmlns="http://www.w3.org/ns/ttml" xmlns:itunes="http://music.apple.com/lyric-ttml-internal" '
    'itunes:timing="Word">'
    "<body><div>"
    '<p begin="00:01.000" end="00:03.000"><span>Hello 你好</span></p>'
    "</div></body>"
    "</tt>"
)


def test_build_amll_url():
    assert build_amll_api_lyrics_url("ncm", 101) == "https://api.amll.dev/v1/lyrics/get?ncmMusicId=101"
    assert build_amll_api_lyrics_url("qq", "mid-123") == "https://api.amll.dev/v1/lyrics/get?qqMusicId=mid-123"


def test_get_amll_data_404_and_429():
    client = mock_client(lambda req: httpx.Response(404, json={}))
    assert __import__("asyncio").run(get_amll_api_data("https://api.amll.dev/v1/lyrics/get?ncmMusicId=1", client)) is None

    client = mock_client(lambda req: httpx.Response(429, json={}))
    assert __import__("asyncio").run(get_amll_api_data("https://api.amll.dev/v1/lyrics/get?ncmMusicId=1", client)) is None


def test_get_amll_data_status_field():
    client = mock_client(lambda req: httpx.Response(200, json={"status": 500, "data": {}}))
    assert __import__("asyncio").run(get_amll_api_data("https://api.amll.dev/v1/lyrics/get?ncmMusicId=1", client)) is None


def test_fetch_amll_lyrics_by_id_ncm():
    def handler(request: httpx.Request) -> httpx.Response:
        assert "ncmMusicId=101" in str(request.url)
        return httpx.Response(200, json={"status": 200, "data": {"lyrics": AMLL_TTML}})

    song = SongResult(id=101, name="Song", artists=[Artist(id=1, name="A")], album=Album(id=1, name="Album"))
    parsed = __import__("asyncio").run(fetch_amll_lyrics_by_id(song, "ncm", mock_client(handler)))
    assert parsed is not None
    assert parsed.lines[0].full_text == "Hello 你好"
    assert parsed.is_word_by_word is True


def test_fetch_amll_lyrics_qq_uses_mid_then_id():
    # qq 平台用 qq_mid 优先（fetchAmllDbLyrics('qq', [mid, id]) 语义）
    def handler(request: httpx.Request) -> httpx.Response:
        assert "qqMusicId=qq-mid" in str(request.url)
        return httpx.Response(200, json={"status": 200, "data": {"lyrics": AMLL_TTML}})

    song = SongResult(
        id=42, name="Song", artists=[Artist(id=1, name="A")], album=Album(id=1, name="Album"), qq_mid="qq-mid"
    )
    parsed = __import__("asyncio").run(fetch_amll_lyrics_by_id(song, "qq", mock_client(handler)))
    assert parsed is not None
    assert parsed.lines[0].full_text == "Hello 你好"


def test_fetch_amll_no_ttml_root_returns_none():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"status": 200, "data": {"lyrics": "<not-ttml/>"}})

    song = SongResult(id=101, name="Song", artists=[Artist(id=1, name="A")], album=Album(id=1, name="Album"))
    parsed = __import__("asyncio").run(fetch_amll_lyrics_by_id(song, "ncm", mock_client(handler)))
    assert parsed is None
