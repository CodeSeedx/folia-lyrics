from folia_lyrics.match_score import calculate_match_score, calculate_match_score_details, normalize_lyric_match_text
from folia_lyrics.types import Album, Artist, SongResult
from folia_lyrics.duration import normalize_lyric_match_duration_ms

# 移植 matchScore.test.ts：Jaccard 打分、时长归一、版本标记、feat 剥离、繁→简 / 假名→罗马字。

ARTIST_GROUP = "高田憂希/山口愛/戸田めぐみ/竹尾歩美"
ALBUM_NEW_GAME = "TVアニメ「NEW GAME!」オープニングテーマ「SAKURAステップ」"


def song(name: str, artists=None, album=None, duration_ms: int = 0, song_id=1) -> SongResult:
    return SongResult(
        id=song_id,
        name=name,
        artists=artists or [Artist(id=1, name="Artist Name")],
        album=Album(id=1, name=album or "Album Name"),
        duration_ms=duration_ms,
    )


def test_normalize_keeps_non_cjk_letters_removes_punctuation():
    assert normalize_lyric_match_text("さよならの夏 - Café!") == "sayonarano夏 café"
    assert normalize_lyric_match_text("안녕, мир?") == "안녕 мир"


def test_normalizes_ms_times_1000_duration():
    score = calculate_match_score(
        {"title": "Night of Bloom (feat. nayuta)", "artist": "Kirara Magic/Xomu/nayuta", "durationMs": 286000000},
        SongResult(
            id=201, name="Night of Bloom",
            artists=[Artist(id=i, name=n) for i, n in enumerate(["Kirara Magic", "Xomu", "nayuta"])],
            album=Album(id=1, name="Night of Bloom"), duration_ms=286000,
        ),
    )
    assert score >= 85


def test_same_title_same_duration_missing_artist_album_below_threshold():
    score = calculate_match_score(
        {"title": "Night of Bloom (feat. nayuta)", "artist": "Kirara Magic/Xomu/nayuta", "album": "Night of Bloom", "durationMs": 286000},
        SongResult(id=202, name="Night of Bloom", artists=[Artist(id=1, name="Ayrex")],
                   album=Album(id=1, name="First Love"), duration_ms=286000),
    )
    assert score < 75


def test_strong_album_hit_identifies_provider_with_unreliable_artist():
    details = calculate_match_score_details(
        {"title": "SAKURAスキップ", "artist": ARTIST_GROUP, "album": ALBUM_NEW_GAME, "durationMs": 249000},
        SongResult(id=401, name="SAKURAスキップ", artists=[Artist(id=1, name="fourfolium")],
                   album=Album(id=1, name=ALBUM_NEW_GAME), duration_ms=249000),
    )
    assert details.title_matched is True
    assert details.artist_matched is False
    assert details.album_matched is True
    assert details.duration_matched is True
    assert details.score >= 75


def test_parenthesized_alias_kept_but_version_marker_significant():
    base_target = {"title": "SAKURAスキップ", "artist": ARTIST_GROUP, "album": ALBUM_NEW_GAME, "durationMs": 249000}
    alias = calculate_match_score_details(
        base_target,
        SongResult(id=402, name="SAKURAスキップ (樱花跳)", artists=[Artist(id=1, name="fourfolium")],
                   album=Album(id=1, name=ALBUM_NEW_GAME), duration_ms=249000),
    )
    instrumental = calculate_match_score_details(
        base_target,
        SongResult(id=403, name="SAKURAスキップ (instrumental)", artists=[Artist(id=1, name="fourfolium")],
                   album=Album(id=1, name=ALBUM_NEW_GAME), duration_ms=249000),
    )
    assert alias.title_matched is True
    assert alias.score >= 75
    assert instrumental.score < alias.score


def test_duration_weight_penalizes_wrong_length():
    target = {"title": "Song Title", "artist": "Artist Name", "album": "Album Name", "durationMs": 200000}
    exact = calculate_match_score(target, song("Song Title", duration_ms=200000, song_id=301))
    wrong = calculate_match_score(target, song("Song Title", duration_ms=245000, song_id=302))
    assert exact == 100
    assert wrong < 75


def test_duration_matched_within_3s_only():
    target = {"title": "Song Title", "artist": "Artist Name", "durationMs": 200000}
    assert calculate_match_score_details(target, song("Song Title", duration_ms=203000)).duration_matched is True
    assert calculate_match_score_details(target, song("Song Title", duration_ms=203001)).duration_matched is False


def test_strips_feat_from_album_and_handles_partial_artists():
    details = calculate_match_score_details(
        {"title": "イグニッション", "artist": "*Luna, ゆある, ねんね", "album": "イグニッション", "durationMs": 200000},
        SongResult(id=501, name="イグニッション (feat. Yuaru、Nenne)",
                   artists=[Artist(id=1, name="*Luna")],
                   album=Album(id=1, name="イグニッション (feat. Yuaru、Nenne)"), duration_ms=200000),
    )
    assert details.title_matched is True
    assert details.artist_matched is True
    assert details.album_matched is True
    assert details.score >= 90


def test_trad_chinese_to_simplified_and_katakana_to_romaji():
    details = calculate_match_score_details(
        {"title": "深藍", "artist": "ルルティア", "album": "NODE from R", "durationMs": 200000},
        SongResult(id=601, name="深蓝", artists=[Artist(id=1, name="RURUTIA")],
                   album=Album(id=1, name="NODE from R"), duration_ms=200000),
    )
    assert details.title_matched is True
    assert details.artist_matched is True
    assert details.score >= 95