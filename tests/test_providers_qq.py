import json

import httpx

from folia_lyrics.providers.qq import _detect_is_qrc, fetch_qq_lyrics, request_qq, search_qq_lyrics
from folia_lyrics.types import Album, Artist, SongResult
from helpers import mock_client, qrc_encrypt

# 移植 qqLyricProvider.test.ts：匿名取词含罗马音、搜索请求方法名、封面/时长归一、QRC 检测。

QQ_SONG = SongResult(
    id=42,
    name="Test song",
    artists=[Artist(id=1, name="Artist")],
    album=Album(id=1, name="Album"),
    duration_ms=60_000,
    qq_mid="qq-mid",
)


def test_fetch_qq_lyrics_parses_roma():
    lyric = "[1000,500](1000,250,0)君(1250,250,0)の"
    trans = "[00:01.00]我喜欢你"
    roma = "[00:01.00]Kimi"

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["request"]["method"] == "GetPlayLyricInfo"
        assert body["request"]["param"]["roma"] == 1
        assert body["request"]["param"]["roma_t"] == 0
        return httpx.Response(
            200,
            json={
                "code": 0,
                "request": {
                    "code": 0,
                    "data": {
                        "lyric": qrc_encrypt(lyric),
                        "trans": qrc_encrypt(trans),
                        "roma": qrc_encrypt(roma),
                    },
                },
            },
        )

    parsed = __import__("asyncio").run(fetch_qq_lyrics(QQ_SONG, mock_client(handler)))
    assert parsed is not None
    assert parsed.is_word_by_word is True
    line = parsed.lines[0]
    assert line.full_text == "君の"
    assert line.translation == "我喜欢你"
    assert line.romanization == "Kimi"


def test_request_qq_retries_on_2001():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] < 3:
            return httpx.Response(200, json={"code": 0, "request": {"code": 2001}})
        return httpx.Response(200, json={"code": 0, "request": {"code": 0, "data": {"ok": True}}})

    data = __import__("asyncio").run(
        request_qq("GetPlayLyricInfo", "music.musichallSong.PlayLyricInfo", {"roma": 1}, mock_client(handler))
    )
    assert data == {"ok": True}
    assert calls["n"] == 3


def test_search_qq_lyrics_method_and_normalization():
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["request"]["method"] == "DoSearchForQQMusicLite"
        return httpx.Response(
            200,
            json={
                "code": 0,
                "request": {
                    "code": 0,
                    "data": {
                        "body": {
                            "item_song": [
                                {
                                    "id": 42,
                                    "mid": "song-mid",
                                    "title": "Test song",
                                    "interval": 60,
                                    "singer": [{"id": 1, "name": "Artist"}],
                                    "album": {"id": 2, "mid": "album-mid", "name": "Album"},
                                }
                            ]
                        }
                    },
                },
            },
        )

    results = __import__("asyncio").run(search_qq_lyrics("Test song", client=mock_client(handler)))
    assert len(results) == 1
    song = results[0]
    assert song.duration_ms == 60_000
    assert song.album.cover_url == "https://y.gtimg.cn/music/photo_new/T002R300x300M000album-mid.jpg?max_age=2592000"
    assert song.qq_mid == "song-mid"


def test_search_qq_lyrics_empty_on_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"code": 0, "request": {"code": 2001}})

    results = __import__("asyncio").run(search_qq_lyrics("x", client=mock_client(handler)))
    assert results == []


def test_detect_is_qrc():
    assert _detect_is_qrc("[0,2250]晴(0,160)天(160,160)") is True
    assert _detect_is_qrc("[00:01.00]plain lyric") is False


def test_fetch_qq_lyrics_plain_lrc_when_not_qrc():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "code": 0,
                "request": {
                    "code": 0,
                    "data": {"lyric": qrc_encrypt("[00:01.00]plain lyric")},
                },
            },
        )

    parsed = __import__("asyncio").run(fetch_qq_lyrics(QQ_SONG, mock_client(handler)))
    assert parsed is not None
    assert parsed.is_word_by_word is False
    assert parsed.lines[0].full_text == "plain lyric"
