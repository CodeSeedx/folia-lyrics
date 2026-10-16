import httpx

from folia_lyrics.automatch import auto_match_best_lyric
from folia_lyrics.providers.netease import extract_netease_lyric_payload
from folia_lyrics.types import Album, Artist, LyricData, SongResult
from helpers import mock_client, qrc_encrypt

# 移植 autoMatchBestLyric.test.ts 的 CLI 语义：可靠逐字胜出、score<75 跳过、纯音乐短路、
# 逐行 fallback、prefer=line、纯音乐来自网易云 flag/提示语时短路。providerCandidate/
# metadataCandidate/exactMatchOnly/chorus 已按 plan 丢弃。

LRC = "[00:01.00]Test lyric"
YRC = "[1000,500](1000,250,0)测(1250,250,0)试"
TRANS = "[00:01.00]译文"


def _song(name: str, artist: str, album: str, duration_ms: int, song_id, **kw) -> SongResult:
    return SongResult(
        id=song_id,
        name=name,
        artists=[Artist(id=1, name=artist)],
        album=Album(id=1, name=album),
        duration_ms=duration_ms,
        **kw,
    )


async def _run(*args, **kw):
    from folia_lyrics.http import make_client

    client = make_client()
    try:
        return await auto_match_best_lyric(*args, **kw, client=client)
    finally:
        await client.aclose()


def test_prefers_word_by_word_netease_over_line_fallback():
    def handler(request: httpx.Request) -> httpx.Response:
        if "cloudsearch" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "code": 200,
                    "result": {
                        "songs": [{"id": 101, "name": "Song Title", "dt": 200000, "ar": [{"name": "Artist Name"}], "al": {}}]
                    },
                },
            )
        if "song/lyric" in str(request.url):
            return httpx.Response(200, json={"code": 200, "yrc": {"lyric": YRC}, "ytlrc": {"lyric": TRANS}})
        raise AssertionError(f"unexpected {request.url}")

    result = __import__("asyncio").run(
        auto_match_best_lyric("Song Title", "Artist Name", 200000, preferred_source="netease", client=mock_client(handler))
    )
    assert result is not None
    assert result.source == "netease"
    assert result.lyrics is not None
    assert result.lyrics.is_word_by_word is True
    assert result.lyrics.lines[0].full_text == "测试"


def test_pure_music_netease_short_circuits():
    def handler(request: httpx.Request) -> httpx.Response:
        if "cloudsearch" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "code": 200,
                    "result": {
                        "songs": [{"id": 101, "name": "Song Title", "dt": 200000, "ar": [{"name": "Artist Name"}], "al": {}}]
                    },
                },
            )
        if "song/lyric" in str(request.url):
            return httpx.Response(
                200,
                json={"code": 200, "lrc": {"lyric": "[00:00.00]纯音乐，请欣赏", "pureMusic": True}},
            )
        raise AssertionError(f"unexpected {request.url}")

    result = __import__("asyncio").run(
        auto_match_best_lyric("Song Title", "Artist Name", 200000, preferred_source="netease", client=mock_client(handler))
    )
    assert result.is_pure_music is True


def test_pure_music_notice_text_without_flag_short_circuits():
    def handler(request: httpx.Request) -> httpx.Response:
        if "cloudsearch" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "code": 200,
                    "result": {
                        "songs": [{"id": 101, "name": "Song Title", "dt": 200000, "ar": [{"name": "Artist Name"}], "al": {}}]
                    },
                },
            )
        if "song/lyric" in str(request.url):
            return httpx.Response(200, json={"code": 200, "lrc": {"lyric": "[00:00.00]纯音乐，请欣赏"}})
        raise AssertionError(f"unexpected {request.url}")

    result = __import__("asyncio").run(
        auto_match_best_lyric("Song Title", "Artist Name", 200000, preferred_source="netease", client=mock_client(handler))
    )
    assert result.is_pure_music is True


def test_qq_word_by_word_wins_over_netease_line_fallback():
    import json

    def handler(request: httpx.Request) -> httpx.Response:
        if "cloudsearch" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "code": 200,
                    "result": {
                        "songs": [{"id": 101, "name": "Song Title", "dt": 200000, "ar": [{"name": "Artist Name"}], "al": {}}]
                    },
                },
            )
        if "song/lyric" in str(request.url):
            return httpx.Response(200, json={"code": 200, "lrc": {"lyric": LRC}})
        if "musicu.fcg" in str(request.url):
            body = json.loads(request.content)
            if body["request"]["method"] == "DoSearchForQQMusicLite":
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
                                            "id": 202,
                                            "mid": "word-mid",
                                            "title": "Song Title",
                                            "interval": 200,
                                            "singer": [{"id": 1, "name": "Artist Name"}],
                                            "album": {"mid": "album-mid", "name": "Album"},
                                        }
                                    ]
                                }
                            },
                        },
                    },
                )
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "request": {
                        "code": 0,
                        "data": {"lyric": qrc_encrypt("[1000,500](1000,250)好(1250,250)歌")},
                    },
                },
            )
        raise AssertionError(f"unexpected {request.url}")

    result = __import__("asyncio").run(
        auto_match_best_lyric("Song Title", "Artist Name", 200000, preferred_source="netease", client=mock_client(handler))
    )
    assert result.source == "qq"
    assert result.lyrics.is_word_by_word is True


def test_line_fallback_used_when_nothing_word_by_word():
    def handler(request: httpx.Request) -> httpx.Response:
        if "cloudsearch" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "code": 200,
                    "result": {
                        "songs": [{"id": 101, "name": "Song Title", "dt": 200000, "ar": [{"name": "Artist Name"}], "al": {}}]
                    },
                },
            )
        if "song/lyric" in str(request.url):
            return httpx.Response(200, json={"code": 200, "lrc": {"lyric": LRC}})
        if "musicu.fcg" in str(request.url):
            return httpx.Response(200, json={"code": 0, "request": {"code": 2001}})
        if "kugou.com" in str(request.url):
            return httpx.Response(500, json={})
        raise AssertionError(f"unexpected {request.url}")

    result = __import__("asyncio").run(
        auto_match_best_lyric("Song Title", "Artist Name", 200000, preferred_source="netease", client=mock_client(handler))
    )
    assert result.source == "netease"
    assert result.lyrics.is_word_by_word is False


def test_prefer_line_returns_first_hit():
    def handler(request: httpx.Request) -> httpx.Response:
        if "cloudsearch" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "code": 200,
                    "result": {
                        "songs": [{"id": 101, "name": "Song Title", "dt": 200000, "ar": [{"name": "Artist Name"}], "al": {}}]
                    },
                },
            )
        if "song/lyric" in str(request.url):
            return httpx.Response(200, json={"code": 200, "lrc": {"lyric": LRC}})
        raise AssertionError(f"unexpected {request.url}")

    result = __import__("asyncio").run(
        auto_match_best_lyric("Song Title", "Artist Name", 200000, preferred_source="netease", prefer="line", client=mock_client(handler))
    )
    assert result.source == "netease"
    assert result.lyrics.is_word_by_word is False


def test_no_match_returns_empty():
    def handler(request: httpx.Request) -> httpx.Response:
        if "cloudsearch" in str(request.url):
            return httpx.Response(200, json={"code": 200, "result": {"songs": []}})
        return httpx.Response(500, json={})

    result = __import__("asyncio").run(
        auto_match_best_lyric("不存在", "不存在", 0, client=mock_client(handler))
    )
    assert result.lyrics is None
    assert result.is_pure_music is False
