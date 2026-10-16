from __future__ import annotations

import re

import jaconv
import opencc

# 移植 matchScore.ts：文本归一（假名→罗马字 + 繁→简 + 去标点）+ Jaccard 相似度 + 加权打分。

_t2s_converter = opencc.OpenCC("t2s")

SCORE_WEIGHTS = {"title": 45, "artist": 25, "album": 30}
AUTO_MATCH_COMPONENT_MISS_SCORE_CAP = 74

# 版本标记（normalize_title_for_match 保留的括号内容）
VERSION_MARKER_PATTERN = re.compile(
    r"(instrumental|inst|off\s*vocal|karaoke|remix|mix|version|ver\.?|cover|live|edit|arrange|"
    r"伴奏|カラオケ|インスト|リミックス|remaster|remastered)",
    re.IGNORECASE,
)
FEAT_PAREN_RE = re.compile(r"[\(\[（【]\s*(feat|featuring|ft)\.?\s+[^\)\]）】]+[\)\]）】]", re.IGNORECASE)
FEAT_TRAILING_RE = re.compile(r"\b(feat|featuring|ft)\.?\s+.+$", re.IGNORECASE)
PAREN_RE = re.compile(r"[\(\[（【]([^\)\]）】]+)[\)\]）】]")
# TS 版用 \p{P}\p{S}（标点+符号，不含空白）；Python 无 \p{...}，用显式字符集。
# 空白单独处理：先剥标点，再把 \s+ 折叠成单个空格（与 TS 顺序一致）。
PUNCT_AND_SYMBOLS_RE = re.compile(
    r"[!\"#$%&'()*+,\-./:;<=>?@\[\\\]^_`{|}~"
    r"，。、；：！？·「」『』（）【】《》〈〉“”‘’…—～￥×÷·]",
    re.UNICODE,
)


def _to_romaji(value: str) -> str:
    # jaconv.kana2alphabet 只认平假名；片假名先转平假名（wanakana.toRomaji 两者都转）
    return jaconv.kana2alphabet(jaconv.kata2hira(value))


def _t2s(value: str) -> str:
    return _t2s_converter.convert(value)


def normalize_lyric_match_text(value: str) -> str:
    romaji = _to_romaji(value)
    simp = _t2s(romaji)
    stripped = PUNCT_AND_SYMBOLS_RE.sub("", simp)
    return re.sub(r"\s+", " ", stripped).lower().strip()


def normalize_title_for_match(value: str) -> str:
    stripped = FEAT_PAREN_RE.sub("", value)
    stripped = FEAT_TRAILING_RE.sub("", stripped)
    stripped = PAREN_RE.sub(
        lambda match: match.group(0) if VERSION_MARKER_PATTERN.search(match.group(1)) else "",
        stripped,
    )
    return normalize_lyric_match_text(stripped)


def string_similarity(s1: str, s2: str, normalizer=None) -> float:
    """Jaccard 字符相似度（同字符集交集/并集）。完全相等 1.0，包含关系用长度比。"""
    if normalizer is None:
        normalizer = normalize_lyric_match_text
    n1 = normalizer(s1)
    n2 = normalizer(s2)
    if not n1 or not n2:
        return 0.0
    if n1 == n2:
        return 1.0
    if n1 in n2 or n2 in n1:
        return min(len(n1), len(n2)) / max(len(n1), len(n2))
    set1, set2 = set(n1), set(n2)
    intersection = len(set1 & set2)
    union = len(set1 | set2)
    return intersection / union if union > 0 else 0.0


def get_artist_text(result) -> str:
    return ", ".join(artist.name for artist in result.artists)


def get_album_text(result) -> str:
    album = result.album.name or ""
    return "" if re.match(r"^unknown album$", album, re.IGNORECASE) else album


def calculate_duration_score(target_ms: int, search_ms: int) -> tuple[float, bool | None]:
    if target_ms <= 0 or search_ms <= 0:
        return 0.9, None
    diff = abs(target_ms - search_ms)
    if diff <= 1000:
        return 1.0, True
    if diff <= 3000:
        return 0.95, True
    if diff <= 5000:
        return 0.75, False
    if diff <= 10000:
        return 0.35, False
    return 0.1, False


def split_artists_for_match(artist_text: str) -> list[str]:
    parts = re.split(r"[,&、/]|feat\.?|ft\.?|featuring|与", artist_text, flags=re.IGNORECASE)
    return [normalize_lyric_match_text(p) for p in parts if p.strip()]


def calculate_artist_similarity(target: str, search: str) -> float:
    t_artists = split_artists_for_match(target)
    s_artists = split_artists_for_match(search)

    if not t_artists or not s_artists:
        return string_similarity(target, search)

    match_count = 0
    for a1 in t_artists:
        for a2 in s_artists:
            if a1 == a2 or (len(a1) >= 3 and a2 in a1) or (len(a2) >= 3 and a1 in a2):
                match_count += 1
                break

    token_sim = match_count / max(len(t_artists), len(s_artists))
    is_main_matched = (
        t_artists[0] == s_artists[0]
        or (len(t_artists[0]) >= 3 and s_artists[0] in t_artists[0])
        or (len(s_artists[0]) >= 3 and t_artists[0] in s_artists[0])
    )
    main_bonus = max(token_sim, 0.7) if is_main_matched else token_sim
    return max(main_bonus, string_similarity(target, search))


def calculate_match_score_details(target: dict, result) -> MatchScoreDetails:
    from folia_lyrics.types import MatchScoreDetails

    from .duration import normalize_lyric_match_duration_ms

    search_title = result.name or ""
    search_artist = get_artist_text(result)
    search_album = get_album_text(result)
    target_duration = normalize_lyric_match_duration_ms(target.get("durationMs") or 0)
    search_duration = normalize_lyric_match_duration_ms(result.duration_ms or 0)

    title_similarity = string_similarity(target.get("title", ""), search_title, normalize_title_for_match)
    title_score = title_similarity * SCORE_WEIGHTS["title"]

    artist_similarity = (
        calculate_artist_similarity(target.get("artist", ""), search_artist)
        if target.get("artist", "").strip()
        else 1.0
    )
    artist_score = artist_similarity * SCORE_WEIGHTS["artist"]

    has_target_album = bool((target.get("album") or "").strip())
    has_search_album = bool(search_album.strip())
    album_similarity = (
        string_similarity(target.get("album", ""), search_album, normalize_title_for_match)
        if has_target_album and has_search_album
        else None
    )
    album_score = (
        SCORE_WEIGHTS["album"] if album_similarity is None and not has_target_album
        else (0 if album_similarity is None else album_similarity * SCORE_WEIGHTS["album"])
    )

    duration_multiplier, duration_matched = calculate_duration_score(target_duration, search_duration)
    identity_score = title_score + artist_score + album_score
    title_matched = title_similarity >= 0.65
    artist_matched = (not target.get("artist", "").strip()) or artist_similarity >= 0.5
    album_matched = (
        None
        if not has_target_album
        else (album_similarity is not None and album_similarity >= 0.65) if has_search_album else None
    )
    has_reliable_identity = artist_matched or album_matched is True
    capped_identity = (
        min(identity_score, AUTO_MATCH_COMPONENT_MISS_SCORE_CAP)
        if (not title_matched or not has_reliable_identity)
        else identity_score
    )
    final_score = capped_identity * duration_multiplier

    return MatchScoreDetails(
        score=min(100, max(0, round(final_score))),
        title_score=title_score,
        artist_score=artist_score,
        album_score=album_score,
        duration_score=duration_multiplier * 100,
        duration_multiplier=duration_multiplier,
        title_similarity=title_similarity,
        artist_similarity=artist_similarity,
        album_similarity=album_similarity,
        title_matched=title_matched,
        artist_matched=artist_matched,
        album_matched=album_matched,
        duration_matched=duration_matched,
    )


def calculate_match_score(target: dict, result) -> int:
    return calculate_match_score_details(target, result).score