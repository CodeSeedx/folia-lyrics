from __future__ import annotations

import httpx

from folia_lyrics.http import BROWSER_UA, make_client
from folia_lyrics.pure_music import has_netease_pure_music_flag, is_pure_music_lyric_text
from folia_lyrics.types import Album, Artist, LyricData, SongResult

# 网易云匿名直连客户端（无嵌入式后端）。接口与 NetEaseCloudMusicApi 的包装路径一致。

ANON_COOKIE_URL = "https://music.163.com/api/register/anonimous"
SEARCH_URL = "https://music.163.com/api/cloudsearch/pc"
LYRIC_URL = "https://music.163.com/api/song/lyric"

REFERER = "https://music.163.com/"


def _default_headers() -> dict[str, str]:
    return {
        "User-Agent": BROWSER_UA,
        "Referer": REFERER,
        "Origin": "https://music.163.com",
    }


class NeteaseClient:
    """匿名直连网易云：搜索 /cloudsearch/pc、取词 /api/song/lyric。"""

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._owns_client = client is None
        self._client = client or make_client()
        self._anon_cookie: str | None = None

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def _ensure_anon_cookie(self) -> None:
        if self._anon_cookie:
            return
        try:
            response = await self._client.post(
                ANON_COOKIE_URL,
                headers=_default_headers(),
                content="",
            )
            data = response.json()
            if isinstance(data, dict) and data.get("code") == 200 and data.get("cookie"):
                self._anon_cookie = str(data["cookie"])
        except Exception:  # noqa: BLE001 - 匿名 cookie 失败不影响后续匿名请求
            self._anon_cookie = ""

    def _headers(self) -> dict[str, str]:
        headers = _default_headers()
        if self._anon_cookie:
            headers["Cookie"] = self._anon_cookie
        return headers

    async def search_songs(self, keyword: str, limit: int = 10, offset: int = 0) -> list[SongResult]:
        await self._ensure_anon_cookie()
        params = {"s": keyword, "type": 1, "limit": limit, "offset": offset}
        response = await self._client.get(SEARCH_URL, params=params, headers=self._headers())
        data = response.json()
        if data.get("code") != 200:
            return []
        songs = (data.get("result") or {}).get("songs") or []
        return [self._normalize_song(raw) for raw in songs]

    def _normalize_song(self, raw: dict) -> SongResult:
        base = raw.get("simpleSong") or raw
        song_id = base.get("id") or raw.get("id") or 0

        raw_artists = base.get("ar") or base.get("artists") or []
        artists = [
            Artist(
                id=artist.get("id") or index,
                name=(artist.get("name") or "").strip(),
            )
            for index, artist in enumerate(raw_artists)
            if (artist.get("name") or "").strip()
        ]

        raw_album = base.get("al") or base.get("album") or {}
        album = Album(
            id=raw_album.get("id") or 0,
            name=raw_album.get("name") or "Unknown Album",
            cover_url=raw_album.get("picUrl") or raw_album.get("cover") or None,
        )

        duration_ms = (
            base.get("durationMs")
            or base.get("dt")
            or base.get("duration")
            or raw.get("duration")
            or raw.get("songLength")
            or 0
        )

        return SongResult(
            id=song_id,
            name=base.get("name") or "Unknown Song",
            artists=artists,
            album=album,
            duration_ms=duration_ms,
            source="netease",
            aliases=[
                *[str(item) for item in (base.get("alias") or [])],
                *[str(item) for item in (base.get("tns") or [])],
            ],
        )

    async def fetch_lyric_payload(self, song_id: int | str) -> dict | None:
        """取 /api/song/lyric 原始响应（供自动匹配先判纯音乐 flag 再解析，避免二次请求）。"""
        await self._ensure_anon_cookie()
        params = {"os": "pc", "id": song_id, "lv": -1, "kv": -1, "tv": -1}
        response = await self._client.get(LYRIC_URL, params=params, headers=self._headers())
        data = response.json()
        if data.get("code") != 200 or not isinstance(data, dict):
            return None
        return data

    async def fetch_lyrics(self, song_id: int | str) -> LyricData | None:
        payload = await self.fetch_lyric_payload(song_id)
        if payload is None:
            return None
        return extract_netease_lyric_payload(payload)


def extract_netease_lyric_payload(source: dict) -> LyricData | None:
    """从 /api/song/lyric 响应里提取并解析：yrc（逐字）优先，其次 lrc。纯音乐返回 None。"""
    from folia_lyrics.format_detection import detect_timed_lyric_format
    from folia_lyrics.parsers import parse_lrc, parse_yrc

    lrc_part = source.get("lrc") or {}
    yrc_part = source.get("yrc") or {}
    ytlrc_part = source.get("ytlrc") or {}
    yromalrc_part = source.get("yromalrc") or {}
    tlyric_part = source.get("tlyric") or {}
    romalrc_part = source.get("romalrc") or {}

    main_lrc = lrc_part.get("lyric")
    yrc_lrc = yrc_part.get("lyric") or (lrc_part.get("yrc") or {}).get("lyric")
    trans_lrc = ytlrc_part.get("lyric") if yrc_lrc else tlyric_part.get("lyric")
    roma_lrc = yromalrc_part.get("lyric") if yrc_lrc else romalrc_part.get("lyric")

    if has_netease_pure_music_flag(source) or is_pure_music_lyric_text(main_lrc):
        return None

    primary = yrc_lrc or main_lrc
    if not primary:
        return None

    if yrc_lrc:
        return parse_yrc(yrc_lrc, trans_lrc or "", roma_lrc or "")
    format_name = detect_timed_lyric_format(primary)
    if format_name in ("ttml", "vtt", "enhanced-lrc"):
        return parse_lrc(primary, trans_lrc or "", roma_lrc or "")
    return parse_lrc(primary, trans_lrc or "", roma_lrc or "")