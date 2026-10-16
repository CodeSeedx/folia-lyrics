from __future__ import annotations

from folia_lyrics.duration import normalize_lyric_match_duration_ms
from folia_lyrics.http import wait_for_timeout
from folia_lyrics.match_score import calculate_match_score_details
from folia_lyrics.providers.amll import fetch_amll_lyrics_by_id
from folia_lyrics.providers.base import AutoMatchResult
from folia_lyrics.providers.kugou import fetch_kugou_lyrics, search_kugou_lyrics
from folia_lyrics.providers.netease import NeteaseClient, extract_netease_lyric_payload
from folia_lyrics.providers.qq import fetch_qq_lyrics, search_qq_lyrics
from folia_lyrics.pure_music import has_netease_pure_music_flag, is_pure_music_lyric_lines, is_pure_music_lyric_text
from folia_lyrics.search_query import build_lyric_search_query
from folia_lyrics.source_priority import build_lyric_source_order
from folia_lyrics.types import LyricData, SongResult
from folia_lyrics.validity import has_renderable_lyrics

# 移植 autoMatchBestLyric.ts：跨源搜索 → selectBestCandidate 打分 → 逐字优先 / 逐行兜底。
# 丢弃 providerCandidate / metadataCandidate / exactMatchOnly / chorus（CLI 场景不需要）。

PROVIDER_SEARCH_TIMEOUT_S = 3.5
PROVIDER_LYRIC_TIMEOUT_S = 5.0
AUTO_MATCH_SEARCH_LIMIT = 10
AUTO_MATCH_MIN_SCORE = 75

_UNSET = object()


def select_best_candidate(source: str, songs: list[SongResult], target: dict, log=None) -> SongResult | None:
    """挑各源候选：打分排序，title 命中且 (artist 或 album 命中) 才算可靠候选，总分 <75 跳过。"""
    if log is None:
        log = print

    def is_reliable_candidate(details) -> bool:
        return details.title_matched and (details.artist_matched or details.album_matched is True)

    scored = sorted(
        (
            {"song": song, "details": calculate_match_score_details(target, song)}
            for song in songs[:AUTO_MATCH_SEARCH_LIMIT]
        ),
        key=lambda item: item["details"].score,
        reverse=True,
    )

    for item in scored:
        details = item["details"]
        log(
            f"[autoMatchBestLyric] {source} candidate \"{item['song'].name}\" "
            f"score={details.score} (title={'hit' if details.title_matched else 'miss'}, "
            f"artist={'hit' if details.artist_matched else 'miss'}, "
            f"album={'n/a' if details.album_matched is None else ('hit' if details.album_matched else 'miss')}, "
            f"duration={'n/a' if details.duration_matched is None else ('hit' if details.duration_matched else 'miss')})"
        )

    best = next((item for item in scored if is_reliable_candidate(item["details"])), scored[0] if scored else None)
    if not best:
        return None

    log(f"[autoMatchBestLyric] Best {source} candidate: \"{best['song'].name}\" score={best['details'].score}")
    if not is_reliable_candidate(best["details"]):
        log(f"[autoMatchBestLyric] Skipping {source} candidate because title and identity fields did not match")
        return None
    if best["details"].score < AUTO_MATCH_MIN_SCORE:
        log(
            f"[autoMatchBestLyric] Skipping {source} candidate because score {best['details'].score} "
            f"is below {AUTO_MATCH_MIN_SCORE}"
        )
        return None
    return best["song"]


def _make_match(
    lyrics: LyricData,
    source: str,
    song: SongResult,
    platform: str | None = None,
    score: int | None = None,
    details=None,
) -> AutoMatchResult:
    return AutoMatchResult(
        lyrics=lyrics,
        source=source,
        song=song,
        score=score,
        details=details,
        is_pure_music=False,
        matched_lyrics_provider_platform=platform,
    )


async def _fetch_netease_and_detect_pure_music(netease_client, song: SongResult) -> AutoMatchResult | None:
    """取网易云歌词并做纯音乐判定：flag/提示语命中 → 返回 is_pure_music 结果短路；否则返回匹配结果。"""
    payload = await wait_for_timeout(
        netease_client.fetch_lyric_payload(song.id),
        PROVIDER_LYRIC_TIMEOUT_S,
        f"NetEase lyric fetch for {song.id}",
        None,
    )
    if payload is None:
        return None
    if has_netease_pure_music_flag(payload):
        return AutoMatchResult(is_pure_music=True, source="netease", song=song)
    lyrics = extract_netease_lyric_payload(payload)
    if lyrics is None:
        if is_pure_music_lyric_text((payload.get("lrc") or {}).get("lyric")):
            return AutoMatchResult(is_pure_music=True, source="netease", song=song)
        return None
    if is_pure_music_lyric_lines(lyrics.lines):
        return AutoMatchResult(is_pure_music=True, source="netease", song=song)
    return _make_match(lyrics, "netease", song)


async def auto_match_best_lyric(
    title: str,
    artist: str,
    duration_ms: int,
    *,
    album: str | None = None,
    preferred_source: str | None = None,
    prefer: str = "word",
    client=None,
    log=None,
) -> AutoMatchResult:
    """搜索并匹配最好的歌词。来源优先级按偏好置顶，逐字歌词优于逐行，纯音乐短路。

    prefer='word'：逐字命中立即返回；逐行仅作 fallback。
    prefer='line'：任意有内容的第一条可靠命中立即返回。
    """
    if log is None:
        log = print

    search_query = build_lyric_search_query(title, artist, album)
    normalized_duration_ms = normalize_lyric_match_duration_ms(duration_ms)
    log(f'[autoMatchBestLyric] Initiating best lyric auto-match for "{search_query}" (Duration: {normalized_duration_ms}ms)')
    target = {"title": title, "artist": artist, "album": album, "durationMs": normalized_duration_ms}

    search_order = build_lyric_source_order(preferred_source)
    owns_http = client is None
    http = client
    try:
        if owns_http:
            from folia_lyrics.http import make_client

            http = make_client()

        netease = NeteaseClient(http)
        line_by_line_fallback: AutoMatchResult | None = None
        failures: list[str] = []
        # 惰性缓存：_UNSET 表示"还没查"，None 表示"查过但无候选"
        netease_candidate_songs: list[SongResult] | None | object = _UNSET
        qq_best_candidate: SongResult | None | object = _UNSET
        kugou_best_candidate: SongResult | None | object = _UNSET

        async def get_netease_candidate_songs() -> list[SongResult]:
            nonlocal netease_candidate_songs
            if netease_candidate_songs is not _UNSET:
                return netease_candidate_songs
            netease_songs = await wait_for_timeout(
                netease.search_songs(search_query, AUTO_MATCH_SEARCH_LIMIT, 0),
                PROVIDER_SEARCH_TIMEOUT_S,
                "NetEase search",
                [],
            )
            best = select_best_candidate("netease", netease_songs, target, log)
            netease_candidate_songs = [best] if best else []
            return netease_candidate_songs

        async def get_qq_best_candidate() -> SongResult | None:
            nonlocal qq_best_candidate
            if qq_best_candidate is not _UNSET:
                return qq_best_candidate
            qq_songs = await wait_for_timeout(
                search_qq_lyrics(search_query, 1, AUTO_MATCH_SEARCH_LIMIT, http),
                PROVIDER_SEARCH_TIMEOUT_S,
                "QQ search",
                [],
            )
            qq_best_candidate = select_best_candidate("qq", qq_songs, target, log)
            return qq_best_candidate

        async def get_kugou_best_candidate() -> SongResult | None:
            nonlocal kugou_best_candidate
            if kugou_best_candidate is not _UNSET:
                return kugou_best_candidate
            kugou_songs = await wait_for_timeout(
                search_kugou_lyrics(search_query, 1, AUTO_MATCH_SEARCH_LIMIT, http),
                PROVIDER_SEARCH_TIMEOUT_S,
                "Kugou search",
                [],
            )
            kugou_best_candidate = select_best_candidate("kugou", kugou_songs, target, log)
            return kugou_best_candidate

        async def try_amll_candidate(platform: str, song: SongResult) -> AutoMatchResult | None:
            log(f"[autoMatchBestLyric] Probing AMLLDB {platform}/{song.id} for \"{song.name or title}\"")
            id_count = 2 if platform == "qq" else 1
            lyrics = await wait_for_timeout(
                fetch_amll_lyrics_by_id(song, platform, http),
                PROVIDER_LYRIC_TIMEOUT_S * id_count,
                f"AMLLDB lyric fetch for {platform}/{song.id}",
                None,
            )
            if not has_renderable_lyrics(lyrics):
                log(f"[autoMatchBestLyric] AMLLDB {platform}/{song.id} returned no TTML lyrics. Continuing with the next source.")
                return None
            log(
                f"[autoMatchBestLyric] Found AMLLDB "
                f"{'word-by-word' if lyrics.is_word_by_word else 'line-by-line'} lyric match from {platform}!"
            )
            return _make_match(lyrics, "amll", song, platform)

        def accept_match(match: AutoMatchResult) -> AutoMatchResult | None:
            nonlocal line_by_line_fallback
            if not has_renderable_lyrics(match.lyrics):
                return None
            if is_pure_music_lyric_lines(match.lyrics.lines):
                match.is_pure_music = True
                return match
            if prefer == "line" or match.lyrics.is_word_by_word:
                return match
            if line_by_line_fallback is None:
                line_by_line_fallback = match
                log(
                    f"[autoMatchBestLyric] Keeping {match.source} line-by-line lyrics as fallback "
                    f"while checking for word-by-word lyrics."
                )
            return None

        for search_source in search_order:
            if search_source == "netease":
                try:
                    candidate_songs = await get_netease_candidate_songs()
                    for song in candidate_songs:
                        log(
                            f"[autoMatchBestLyric] Checking NetEase candidate: \"{song.name}\" "
                            f"by \"{', '.join(a.name for a in song.artists)}\""
                        )
                        result = await _fetch_netease_and_detect_pure_music(netease, song)
                        if result is None:
                            continue
                        if result.is_pure_music:
                            return result
                        accepted = accept_match(result)
                        if accepted is not None:
                            return accepted
                except Exception as exc:  # noqa: BLE001
                    failures.append(f"netease: {exc}")
                    log(f"[autoMatchBestLyric] NetEase search/fetch failed: {exc}")
            elif search_source == "amll":
                try:
                    if line_by_line_fallback is not None and prefer == "line":
                        continue
                    netease_candidates = await get_netease_candidate_songs()
                    if not netease_candidates:
                        log("[autoMatchBestLyric] Skipping AMLLDB auto probe because no reliable NetEase candidate id was found.")
                        continue
                    for song in netease_candidates:
                        result = await try_amll_candidate("ncm", song)
                        if result is not None:
                            accepted = accept_match(result)
                            if accepted is not None:
                                return accepted
                except Exception as exc:  # noqa: BLE001
                    failures.append(f"amll: {exc}")
                    log(f"[autoMatchBestLyric] AMLLDB probe failed: {exc}")
            elif search_source == "qq":
                try:
                    best_candidate = await get_qq_best_candidate()
                    for song in [best_candidate] if best_candidate else []:
                        log(
                            f"[autoMatchBestLyric] Checking QQ candidate: \"{song.name}\" "
                            f"by \"{', '.join(a.name for a in song.artists)}\""
                        )
                        lyrics = await wait_for_timeout(
                            fetch_qq_lyrics(song, http),
                            PROVIDER_LYRIC_TIMEOUT_S,
                            f"QQ lyric fetch for {song.id}",
                            None,
                        )
                        if not has_renderable_lyrics(lyrics):
                            continue
                        accepted = accept_match(_make_match(lyrics, "qq", song))
                        if accepted is not None:
                            return accepted
                except Exception as exc:  # noqa: BLE001
                    failures.append(f"qq: {exc}")
                    log(f"[autoMatchBestLyric] QQ search/fetch failed: {exc}")
            elif search_source == "kugou":
                try:
                    best_candidate = await get_kugou_best_candidate()
                    for song in [best_candidate] if best_candidate else []:
                        log(
                            f"[autoMatchBestLyric] Checking Kugou candidate: \"{song.name}\" "
                            f"by \"{', '.join(a.name for a in song.artists)}\""
                        )
                        lyrics = await wait_for_timeout(
                            fetch_kugou_lyrics(song, http),
                            PROVIDER_LYRIC_TIMEOUT_S,
                            f"Kugou lyric fetch for {song.id}",
                            None,
                        )
                        if not has_renderable_lyrics(lyrics):
                            continue
                        accepted = accept_match(_make_match(lyrics, "kugou", song))
                        if accepted is not None:
                            return accepted
                except Exception as exc:  # noqa: BLE001
                    failures.append(f"kugou: {exc}")
                    log(f"[autoMatchBestLyric] Kugou search/fetch failed: {exc}")

        if line_by_line_fallback is not None:
            log(
                f"[autoMatchBestLyric] No word-by-word lyric match found; using "
                f"{line_by_line_fallback.source} line-by-line fallback."
            )
            return line_by_line_fallback

        # CLI 扩展：偏好 AMLL 且上面没探到（folia 中 amll 置顶会因缺候选 ID 直接跳过），
        # 这里对网易云候选强探一次，保证 --source amll 可用。
        if preferred_source == "amll":
            log("[autoMatchBestLyric] Preferred source is AMLL; forcing direct AMLLDB probe for NetEase candidates.")
            netease_candidates = await get_netease_candidate_songs()
            for song in netease_candidates:
                result = await try_amll_candidate("ncm", song)
                if result is not None:
                    return result

        log("[autoMatchBestLyric] No reliable lyric match found across any source.")
        return AutoMatchResult(is_pure_music=False, failures=failures)
    finally:
        if owns_http and http is not None:
            await http.aclose()