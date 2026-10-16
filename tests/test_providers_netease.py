import httpx

from folia_lyrics.providers.netease import (
    NeteaseClient,
    extract_netease_lyric_payload,
)
from helpers import mock_client

# 移植 qqLyricProvider/kugouLyricProvider/neteaseProcessing 测试语义：
# 归一化、匿名 flag、纯音乐短路、错误 code 返回 None。

SEARCH_RESPONSE = {
    "code": 200,
    "result": {
        "songs": [
            {
                "id": 101,
                "name": "Song Title",
                "dt": 200000,
                "ar": [{"id": 1, "name": "Artist Name"}],
                "al": {"id": 2, "name": "Album", "picUrl": "http://cover/1.jpg"},
                "alias": ["别名"],
            }
        ]
    },
}


def test_netease_search_normalizes_song():
    client = mock_client(lambda req: httpx.Response(200, json=SEARCH_RESPONSE))
    netease = NeteaseClient(client)
    songs = __import__("asyncio").run(netease.search_songs("Song Title"))
    assert len(songs) == 1
    song = songs[0]
    assert song.id == 101
    assert song.name == "Song Title"
    assert song.artists[0].name == "Artist Name"
    assert song.album.name == "Album"
    assert song.album.cover_url == "http://cover/1.jpg"
    assert song.duration_ms == 200000
    assert song.source == "netease"
    assert song.aliases == ["别名"]


def test_netease_search_error_code_returns_empty():
    client = mock_client(lambda req: httpx.Response(200, json={"code": 404}))
    netease = NeteaseClient(client)
    songs = __import__("asyncio").run(netease.search_songs("x"))
    assert songs == []


def test_extract_netease_lyric_payload_pure_music_flag():
    assert extract_netease_lyric_payload({"lrc": {"lyric": "x", "pureMusic": True}}) is None
    assert extract_netease_lyric_payload({"pureMusic": True, "lrc": {"lyric": "x"}}) is None


def test_extract_netease_lyric_payload_notice_text():
    assert extract_netease_lyric_payload({"lrc": {"lyric": "[00:00.00]纯音乐，请欣赏"}}) is None


def test_extract_netease_lyric_payload_plain_lrc():
    parsed = extract_netease_lyric_payload(
        {"lrc": {"lyric": "[00:01.00]Hello"}, "tlyric": {"lyric": "[00:01.00]你好"}}
    )
    assert parsed is not None
    assert parsed.is_word_by_word is False
    assert any(line.full_text == "Hello" and line.translation == "你好" for line in parsed.lines)


def test_extract_netease_lyric_payload_yrc():
    parsed = extract_netease_lyric_payload(
        {"yrc": {"lyric": "[1000,500](1000,250,0)你(1250,250,0)好"}, "ytlrc": {"lyric": "[00:01.00]你好"}}
    )
    assert parsed is not None
    assert parsed.is_word_by_word is True
    assert parsed.lines[0].full_text == "你好"
