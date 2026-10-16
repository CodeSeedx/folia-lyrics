from __future__ import annotations

import asyncio
import base64
import random
import re
import time

import httpx

from folia_lyrics.decrypt.qrc import qrc_decrypt
from folia_lyrics.http import make_client
from folia_lyrics.types import Album, Artist, LyricData, SongResult
from folia_lyrics.parsers import parse_qrc

# QQ 音乐歌词：musicu.fcg 统一入口，搜索 + PlayLyricInfo 取词（QRC 加密 hex → 3DES 解密）。

MUSICU_URL = "https://u.y.qq.com/cgi-bin/musicu.fcg?format=json"
QQ_HEADERS = {
    "Cookie": "tmeLoginType=-1;",
    "User-Agent": "okhttp/3.14.9",
    "Content-Type": "application/json",
}

COMM = {
    "ct": 11,
    "cv": "1003006",
    "v": "1003006",
    "tmeAppID": "qqmusiclight",
}

QRC_HEX_RE = re.compile(r"\[\d+,\d+\]")


def _to_base64(value: str) -> str:
    return base64.b64encode(value.encode("utf-8")).decode("ascii")


def _detect_is_qrc(content: str) -> bool:
    return "(" in content and ")" in content and bool(QRC_HEX_RE.search(content))


async def request_qq(method: str, module: str, param: dict, client: httpx.AsyncClient | None = None) -> dict:
    """POST musicu.fcg，返回 request.data。2001（瞬时限流/反爬）时带随机退避重试。

    QQ 对 qqmusiclight 端点的搜索有较强的突发风控（连续请求会出现 2001），
    随机退避 + search_id 每次重新生成能明显降低失败概率。
    """
    owns = client is None
    http = client or make_client()
    try:
        last_code = None
        for attempt in range(5):
            fresh_param = dict(param)
            if "search_id" in param:
                fresh_param["search_id"] = str(
                    int(time.time() * 1000) % 86400000 + int(random.random() * 100000000000000)
                )
            payload = {"comm": COMM, "request": {"method": method, "module": module, "param": fresh_param}}
            response = await http.post(MUSICU_URL, json=payload, headers=QQ_HEADERS)
            data = response.json()
            code = data.get("code")
            request_code = (data.get("request") or {}).get("code")
            last_code = request_code if request_code is not None else code
            if code == 0 and request_code in (0, None):
                return (data.get("request") or {}).get("data") or {}
            if attempt < 4:
                await asyncio.sleep(1.2 * (attempt + 1) + random.random() * 1.2)
        raise RuntimeError(f"QQ Music API error: code {last_code}")
    finally:
        if owns:
            await http.aclose()


async def search_qq_lyrics(keyword: str, page: int = 1, page_size: int = 20, client: httpx.AsyncClient | None = None) -> list[SongResult]:
    safe_keyword = keyword.strip()
    if not safe_keyword:
        return []

    param = {
        "search_id": str(int(time.time() * 1000) % 86400000 + int(random.random() * 100000000000000)),
        "remoteplace": "search.android.keyboard",
        "query": safe_keyword[:60],
        "search_type": 0,
        "num_per_page": page_size,
        "page_num": page,
        "highlight": 0,
        "nqc_flag": 0,
        "page_id": 1,
        "grp": 1,
    }
    try:
        data = await request_qq("DoSearchForQQMusicLite", "music.search.SearchCgiService", param, client)
    except Exception as exc:  # noqa: BLE001
        print(f"[QQMusic] Search failed: {exc}")
        return []

    songs = (data.get("body") or {}).get("item_song") or []
    results: list[SongResult] = []
    for info in songs:
        artists = [
            Artist(id=s.get("id") or index, name=s.get("name") or "Unknown Artist")
            for index, s in enumerate(info.get("singer") or [])
        ]
        album = info.get("album") or {}
        album_mid = album.get("mid")
        cover_url = (
            f"https://y.gtimg.cn/music/photo_new/T002R300x300M000{album_mid}.jpg?max_age=2592000"
            if album_mid
            else None
        )
        song_id = info.get("id") or 0
        results.append(
            SongResult(
                id=song_id,
                name=info.get("title") or "Unknown Song",
                artists=artists,
                album=Album(
                    id=album.get("id") or 0,
                    name=album.get("name") or "Unknown Album",
                    cover_url=cover_url,
                ),
                duration_ms=int(info.get("interval") or 0) * 1000,
                qq_mid=info.get("mid"),
                source="qq",
            )
        )
    return results


async def fetch_qq_lyrics(song: SongResult, client: httpx.AsyncClient | None = None) -> LyricData | None:
    if not song.qq_mid and not song.id:
        return None

    artists_str = ", ".join(artist.name for artist in song.artists)
    song_id = int(song.id) if isinstance(song.id, int) else song.id
    param = {
        "albumName": _to_base64(song.album.name or ""),
        "crypt": 1,
        "ct": 19,
        "cv": 2111,
        "interval": int(song.duration_ms / 1000),
        "lrc_t": 0,
        "qrc": 1,
        "qrc_t": 0,
        "roma": 1,
        "roma_t": 0,
        "singerName": _to_base64(artists_str),
        "songID": song_id,
        "songName": _to_base64(song.name),
        "trans": 1,
        "trans_t": 0,
        "type": 0,
    }

    try:
        data = await request_qq("GetPlayLyricInfo", "music.musichallSong.PlayLyricInfo", param, client)
        encrypted_lyric_hex = data.get("lyric")
        if not encrypted_lyric_hex:
            return None

        decrypted_lyric = qrc_decrypt(encrypted_lyric_hex)
        decrypted_trans = qrc_decrypt(data["trans"]) if data.get("trans") else ""
        decrypted_roma = qrc_decrypt(data["roma"]) if data.get("roma") else ""

        is_qrc = _detect_is_qrc(decrypted_lyric)
        if is_qrc:
            parsed = parse_qrc(decrypted_lyric, decrypted_trans or "", decrypted_roma or "")
        else:
            from folia_lyrics.parsers import parse_lrc

            parsed = parse_lrc(decrypted_lyric, decrypted_trans or "", decrypted_roma or "")
        parsed.is_word_by_word = is_qrc
        return parsed
    except Exception as exc:  # noqa: BLE001
        print(f"[QQMusic] Fetch lyrics failed: {exc}")
        return None