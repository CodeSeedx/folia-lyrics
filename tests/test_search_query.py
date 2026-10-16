from folia_lyrics.search_query import (
    build_kugou_lyric_search_query,
    build_lyric_search_query,
    normalize_song_title_for_lyric_search,
)

# 移植 searchQuery.test.ts：专辑长名截断、重复歌手前缀剥离、Kugou 结构化查询。

ALBUM_NEW_GAME = "TVアニメ「NEW GAME!」オープニングテーマ「SAKURAステップ」"
ARTISTS = "高田憂希/山口愛/戸田めぐみ/竹尾歩美"
LONG_ALBUM = (
    f"{ALBUM_NEW_GAME} 歌：fourfolium（高田憂希／山口愛／戸田めぐみ／竹尾歩美） "
    "※読み：fourfolium＝フォーフォリウム"
)


def test_trims_noisy_tail_from_long_album():
    query = build_lyric_search_query("SAKURAスキップ", ARTISTS, LONG_ALBUM)
    assert query == f"SAKURAスキップ - {ARTISTS} - {ALBUM_NEW_GAME}"


def test_keeps_normal_album_name_unchanged():
    query = build_lyric_search_query("Night of Bloom", "Kirara Magic/Xomu/nayuta", "Night of Bloom")
    assert query == "Night of Bloom - Kirara Magic/Xomu/nayuta - Night of Bloom"


def test_removes_duplicated_provider_artist_prefix():
    query = build_lyric_search_query(
        "HOYO-MiX、AURORA - 挪德卡莱 Nod-Krai",
        "HOYO-MiX, AURORA",
        "原神-幽暮衬映之月 Outside It Is Growing Dark",
    )
    assert query == "挪德卡莱 Nod-Krai - HOYO-MiX, AURORA - 原神-幽暮衬映之月 Outside It Is Growing Dark"


def test_does_not_remove_title_prefix_that_is_not_artist():
    assert normalize_song_title_for_lyric_search("Part I - Nod-Krai", "HOYO-MiX") == "Part I - Nod-Krai"


def test_kugou_uses_title_segment_from_structured_query():
    structured = f"SAKURAスキップ - {ARTISTS} - {ALBUM_NEW_GAME}"
    assert build_kugou_lyric_search_query(structured) == "SAKURAスキップ"


def test_kugou_keeps_unstructured_keyword():
    assert build_kugou_lyric_search_query("SAKURAスキップ fourfolium") == "SAKURAスキップ fourfolium"