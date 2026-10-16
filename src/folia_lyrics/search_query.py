from __future__ import annotations

import re

from folia_lyrics.match_score import normalize_lyric_match_text

# 移植 searchQuery.ts：构造歌词搜索查询。

MAX_ALBUM_QUERY_LENGTH = 48


def _normalize_artist_identity(value: str) -> str:
    return normalize_lyric_match_text(value).replace(" ", "")


def normalize_song_title_for_lyric_search(title: str | None, artist: str | None) -> str:
    trimmed_title = (title or "").strip()
    trimmed_artist = (artist or "").strip()
    if not trimmed_title or not trimmed_artist:
        return trimmed_title

    separator = re.match(r"^(.+?)\s+-\s+(.+)$", trimmed_title)
    if not separator:
        return trimmed_title

    return (
        separator.group(2).strip()
        if _normalize_artist_identity(separator.group(1)) == _normalize_artist_identity(trimmed_artist)
        else trimmed_title
    )


def normalize_album_for_lyric_search(album: str | None) -> str | None:
    trimmed = (album or "").strip()
    if not trimmed:
        return None
    if len(trimmed) <= MAX_ALBUM_QUERY_LENGTH:
        return trimmed

    compact = re.sub(r"\s*※.*$", "", trimmed)
    compact = re.sub(r"\s*(?:歌|歌唱|アーティスト|Artist)\s*[:：]?\s*.+$", "", compact, flags=re.IGNORECASE).strip()

    if len(compact) <= MAX_ALBUM_QUERY_LENGTH:
        return compact
    return compact[:MAX_ALBUM_QUERY_LENGTH].strip()


def build_lyric_search_query(title: str | None, artist: str | None, album: str | None = None) -> str:
    return " - ".join(
        part.strip()
        for part in [
            normalize_song_title_for_lyric_search(title, artist),
            (artist or "").strip(),
            normalize_album_for_lyric_search(album) or "",
        ]
        if part.strip()
    )


def build_kugou_lyric_search_query(keyword: str) -> str:
    trimmed = keyword.strip()
    if not trimmed:
        return trimmed
    structured_title = trimmed.split(" - ")[0].strip()
    return structured_title or trimmed