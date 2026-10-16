from __future__ import annotations

import httpx

from folia_lyrics.http import make_client
from folia_lyrics.parsers import parse_ttml
from folia_lyrics.types import LyricData, SongResult

# AMLL TTML DB 官方 API（https://amll.dev）：按平台 ID 探测，不提供搜索。
# 一次只传一个音乐 ID（同平台多 ID 按交集匹配，会查空）。

AMLL_API_BASE_URL = "https://api.amll.dev"
AMLL_API_TIMEOUT_S = 5.0

PLATFORM_QUERY_KEYS = {
    "ncm": "ncmMusicId",
    "qq": "qqMusicId",
}


def build_amll_api_lyrics_url(platform: str, music_id: int | str) -> str:
    query_key = PLATFORM_QUERY_KEYS[platform]
    return f"{AMLL_API_BASE_URL}/v1/lyrics/get?{query_key}={music_id}"


async def get_amll_api_data(url: str, client: httpx.AsyncClient | None = None) -> object | None:
    """GET 并解析 JSON。未收录（404）、限流（429）和其他非 200 都返回 None，不重试。"""
    owns = client is None
    http = client or make_client(timeout=AMLL_API_TIMEOUT_S)
    try:
        response = await http.get(url, headers={"Accept": "application/json"})
        if response.status_code == 429:
            print("[AMLLDB] Rate limited by api.amll.dev")
        if response.status_code != 200:
            return None
        body = response.json()
        if not isinstance(body, dict):
            return None
        if body.get("status") != 200:
            return None
        return body.get("data")
    finally:
        if owns:
            await http.aclose()


async def fetch_amll_lyrics_by_id(
    song: SongResult,
    platform: str = "ncm",
    client: httpx.AsyncClient | None = None,
) -> LyricData | None:
    """按来源平台的音乐 ID 探测 TTML；传入的 song.id 只用作 ncm/qq 平台探测的输入。"""
    if platform not in PLATFORM_QUERY_KEYS:
        return None
    if platform == "ncm":
        music_id = song.id
    elif platform == "qq":
        music_id = song.qq_mid or song.id
    else:
        return None
    if music_id is None or str(music_id) == "":
        return None

    url = build_amll_api_lyrics_url(platform, music_id)
    data = await get_amll_api_data(url, client)
    if not isinstance(data, dict):
        return None
    lyrics = data.get("lyrics")
    if not lyrics or not isinstance(lyrics, str) or "<tt" not in lyrics:
        return None

    parsed = parse_ttml(lyrics)
    if not parsed.lines:
        return None
    return parsed