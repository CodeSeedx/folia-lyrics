from __future__ import annotations

import base64
import hashlib
import re
import time
from urllib.parse import urlencode

import httpx

from folia_lyrics.decrypt.krc import KRC_HEADER, krc_decrypt
from folia_lyrics.http import make_client
from folia_lyrics.search_query import build_kugou_lyric_search_query
from folia_lyrics.types import Album, Artist, LyricData, SongResult

# 酷狗歌词：带盐 MD5 签名的 GET 请求。
# 搜索 complexsearch.kugou.com（失败降级 mobiles.kugou.com），取词两步：search 拿 id/accesskey → download 拿 base64 内容。

KG_SALT = "LnT6xpN3khm36zse0QzvmgTZ3waWdRSA"

SEARCH_URL = "http://complexsearch.kugou.com/v2/search/song"
SEARCH_OLD_URL = "http://mobiles.kugou.com/api/v3/search/song"
LYRIC_SEARCH_URL = "https://lyrics.kugou.com/v1/search"
LYRIC_DOWNLOAD_URL = "http://lyrics.kugou.com/download"

TIMED_LYRIC_RE = re.compile(
    r"\[\d{1,2}:\d{2}(?:[.:]\d{1,3})?\]|<\d{1,2}:\d{2}(?:[.:]\d{1,3})?>|WEBVTT"
)


def sign_params(params: dict) -> str:
    """签名：盐 + 排序后的 key=value + 盐，MD5。"""
    sorted_str = "".join(f"{key}={params[key]}" for key in sorted(params))
    return hashlib.md5((KG_SALT + sorted_str + KG_SALT).encode("utf-8")).hexdigest()


def _kg_request_headers(module: str, client_time_ms: int, mid: str) -> dict[str, str]:
    return {
        "User-Agent": f"Android14-1070-11070-201-0-{module}-wifi",
        "Connection": "Keep-Alive",
        "Accept-Encoding": "gzip, deflate",
        "KG-Rec": "1",
        "KG-RC": "1",
        "KG-CLIENTTIMEMS": str(client_time_ms),
        "mid": mid,
    }


def _build_signed_url(url: str, params: dict, module: str) -> tuple[str, dict[str, str]]:
    client_time_ms = int(time.time() * 1000)
    client_time_sec = client_time_ms // 1000
    mid = hashlib.md5(str(client_time_ms).encode("utf-8")).hexdigest()

    final_params = dict(params)
    if module != "Lyric":
        final_params.update(
            {
                "userid": "0",
                "appid": "3116",
                "token": "",
                "clienttime": client_time_sec,
                "iscorrection": "1",
                "uuid": "-",
                "mid": mid,
                "dfid": "-",
                "clientver": "11070",
                "platform": "AndroidFilter",
            }
        )
    else:
        final_params.update({"appid": "3116", "clientver": "11070"})

    final_params["signature"] = sign_params(final_params)
    signed_url = f"{url}?{urlencode({k: str(v) for k, v in final_params.items()})}"
    return signed_url, _kg_request_headers(module, client_time_ms, mid)


async def request_kugou(url: str, params: dict, module: str, client: httpx.AsyncClient | None = None) -> dict:
    owns = client is None
    http = client or make_client()
    try:
        signed_url, headers = _build_signed_url(url, params, module)
        response = await http.get(signed_url, headers=headers)
        data = response.json()
        error_code = data.get("error_code", 0)
        if error_code not in (0, 200):
            raise RuntimeError(f"Kugou API error: code {error_code}, msg {data.get('error_msg')}")
        return data
    finally:
        if owns:
            await http.aclose()


def _normalize_kg_song(info: dict) -> SongResult | None:
    hash_value = str(info.get("FileHash") or info.get("hash") or "").upper()
    if not hash_value:
        return None

    if "FileHash" in info or "Singers" in info:
        artists = [
            Artist(id=idx, name=s.get("name") or "Unknown Artist")
            for idx, s in enumerate(info.get("Singers") or [])
        ]
    else:
        artist_names = [n.strip() for n in str(info.get("singername") or "").split("、") if n.strip()]
        artists = [Artist(id=idx, name=name) for idx, name in enumerate(artist_names)]

    album = info.get("AlbumName") or info.get("album_name") or "Unknown Album"
    album_id = info.get("AlbumID") or info.get("album_id") or 0
    duration = (int(info.get("Duration") or info.get("duration") or 0) or 0) * 1000

    return SongResult(
        id=hash_value,
        name=info.get("SongName") or info.get("songname") or "Unknown Song",
        artists=artists,
        album=Album(id=album_id, name=album),
        duration_ms=duration,
        kg_hash=hash_value,
        album_audio_id=info.get("album_audio_id") or info.get("MixSongID") or info.get("mixsongid"),
        source="kugou",
    )


async def search_kugou_lyrics(keyword: str, page: int = 1, page_size: int = 20, client: httpx.AsyncClient | None = None) -> list[SongResult]:
    search_keyword = build_kugou_lyric_search_query(keyword)
    if not search_keyword:
        return []

    owns = client is None
    http = client or make_client()
    try:
        try:
            data = await request_kugou(
                SEARCH_URL,
                {"sorttype": "0", "keyword": search_keyword, "pagesize": page_size, "page": page},
                "SearchSong",
                http,
            )
            lists = (data.get("data") or {}).get("lists") or []
            results = [r for r in (_normalize_kg_song(item) for item in lists) if r]
            if results:
                return results
            return await _search_kugou_old(search_keyword, page, page_size, http)
        except Exception as exc:  # noqa: BLE001
            print(f"[Kugou] Search failed, trying old API: {exc}")
            return await _search_kugou_old(search_keyword, page, page_size, http)
    finally:
        if owns:
            await http.aclose()


async def _search_kugou_old(keyword: str, page: int, page_size: int, client: httpx.AsyncClient) -> list[SongResult]:
    params = {
        "showtype": "14",
        "highlight": "",
        "pagesize": str(page_size),
        "tag_aggr": "1",
        "plat": "0",
        "sver": "5",
        "keyword": keyword,
        "correct": "1",
        "api_ver": "1",
        "version": "9108",
        "page": str(page),
    }
    try:
        response = await client.get(
            f"{SEARCH_OLD_URL}?{urlencode(params)}",
            headers={"User-Agent": "Android14-1070-11070-201-0-SearchSong-wifi"},
        )
        data = response.json()
        lists = (data.get("data") or {}).get("info") or []
        return [r for r in (_normalize_kg_song(item) for item in lists) if r]
    except Exception as exc:  # noqa: BLE001
        print(f"[Kugou] Fallback search also failed: {exc}")
        return []


def _looks_like_timed_lyric(text: str) -> bool:
    return bool(TIMED_LYRIC_RE.search(text)) or text.lstrip().startswith("WEBVTT")


def decode_kugou_downloaded_lyric(content_bytes: bytes, content_type: object) -> tuple[str, str]:
    """解密 Kugou 下载内容：contenttype == '2' 或无 krc1 头 → 明文；否则 krc_decrypt。"""
    is_plain_text_content = str(content_type) == "2"

    if is_plain_text_content or not content_bytes.startswith(KRC_HEADER):
        text = content_bytes.decode("utf-8", errors="replace").lstrip("﻿")
        from folia_lyrics.format_detection import detect_timed_lyric_format

        return text, detect_timed_lyric_format(text)

    try:
        text = krc_decrypt(content_bytes)
        return text, "krc"
    except Exception as exc:  # noqa: BLE001
        fallback_text = content_bytes.decode("utf-8", errors="replace").lstrip("﻿")
        if _looks_like_timed_lyric(fallback_text):
            print(f"[Kugou] KRC decrypt failed; using plain lyric fallback: {exc}")
            from folia_lyrics.format_detection import detect_timed_lyric_format

            return fallback_text, detect_timed_lyric_format(fallback_text)
        raise


async def fetch_kugou_lyrics(song: SongResult, client: httpx.AsyncClient | None = None) -> LyricData | None:
    if not song.kg_hash:
        return None

    artists_str = ", ".join(a.name for a in song.artists) or ""
    album_audio_id = song.album_audio_id

    search_params: dict = {
        "duration": song.duration_ms,
        "hash": song.kg_hash,
        "keyword": f"{artists_str} - {song.name}",
        "lrctxt": "1",
        "man": "no",
    }
    if album_audio_id is not None and str(album_audio_id) != "":
        search_params["album_audio_id"] = album_audio_id

    owns = client is None
    http = client or make_client()
    try:
        try:
            search_res = await request_kugou(LYRIC_SEARCH_URL, search_params, "Lyric", http)
            candidates = search_res.get("candidates") or []
            if not candidates:
                return None
            best = candidates[0]

            download_res = await request_kugou(
                LYRIC_DOWNLOAD_URL,
                {
                    "accesskey": best.get("accesskey"),
                    "charset": "utf8",
                    "client": "mobi",
                    "fmt": "krc",
                    "id": best.get("id"),
                    "ver": "1",
                },
                "Lyric",
                http,
            )
            base64_str = download_res.get("content")
            if not base64_str:
                return None

            content_bytes = base64.b64decode(base64_str)
            lyric_text, format_name = decode_kugou_downloaded_lyric(content_bytes, download_res.get("contenttype"))

            from folia_lyrics.parsers import parse_krc, parse_lrc

            if format_name == "krc":
                parsed = parse_krc(lyric_text, "")
            else:
                parsed = parse_lrc(lyric_text, "")
            parsed.is_word_by_word = format_name in ("krc", "enhanced-lrc")
            return parsed
        except Exception as exc:  # noqa: BLE001
            print(f"[Kugou] Fetch lyrics failed: {exc}")
            return None
    finally:
        if owns:
            await http.aclose()