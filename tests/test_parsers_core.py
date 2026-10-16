import pytest

from folia_lyrics.parsers import (
    decode_embedded_language_track,
    find_translations_for_sorted_start_times,
    is_interlude_line,
    parse_krc,
    parse_lrc,
    parse_qrc,
    parse_timed_text_entries,
    parse_ttml,
    parse_yrc,
)

# 移植 parserCore.test.ts：LRC 译文配对 + 间奏、YRC/QRC/KRC 字级时间、QRC 前导文本、
# TTML 最小解析、译文窗口边界。enhanced-lrc / VTT 按 MVP 决策不做。


def test_lrc_bilingual_with_interlude():
    lyrics = parse_lrc(
        "[00:04.00]Hello world\n[00:10.00]再见",
        "[00:04.20]你好 世界\n[00:10.10]Goodbye",
    )
    assert len(lyrics.lines) == 3
    assert lyrics.lines[0].full_text == "......"
    assert lyrics.lines[1].full_text == "Hello world"
    assert lyrics.lines[1].translation == "你好 世界"
    assert lyrics.lines[2].full_text == "再见"
    assert lyrics.lines[2].translation == "Goodbye"


def test_lrc_out_of_order_sorted():
    lyrics = parse_lrc("[00:10.00]Second\n[00:04.00]First", "[00:10.10]Deuxieme\n[00:04.20]Premier")
    assert len(lyrics.lines) == 3
    assert lyrics.lines[0].full_text == "......"
    assert lyrics.lines[1].full_text == "First"
    assert lyrics.lines[1].translation == "Premier"
    assert lyrics.lines[2].full_text == "Second"
    assert lyrics.lines[2].translation == "Deuxieme"


def test_lrc_excerpt_harowai():
    excerpt = "\n".join(
        [
            "[00:12.428]ハロ窓を開けて小さく呟いた",
            "[00:17.798]ハワユ誰もいない部屋で一人",
            "[00:22.266]モーニン朝が来たよ",
        ]
    )
    lyrics = parse_lrc(excerpt)
    assert len(lyrics.lines) == 4
    assert lyrics.lines[0].full_text == "......"
    assert lyrics.lines[1].full_text == "ハロ窓を開けて小さく呟いた"
    assert lyrics.lines[2].full_text == "ハワユ誰もいない部屋で一人"
    assert lyrics.lines[3].full_text == "モーニン朝が来たよ"
    assert lyrics.lines[1].translation is None
    assert len(lyrics.lines[1].words) > 5
    # 词间时间非递减
    prev_start = -1.0
    for word in lyrics.lines[1].words:
        assert word.start_time >= prev_start
        prev_start = word.start_time


def test_parse_yrc_with_translation_and_word_timing():
    lyrics = parse_yrc("[1000,800](1000,250,0)你(1250,250,0)好", "[00:01.00]hello")
    assert len(lyrics.lines) == 1
    line = lyrics.lines[0]
    assert line.start_time == 1.0
    assert line.end_time == 1.8
    assert line.full_text == "你好"
    assert line.translation == "hello"
    assert [w.text for w in line.words] == ["你", "好"]


def test_parse_qrc_with_translation_and_word_timing():
    lyrics = parse_qrc("[1000,800](1000,250)你(1250,250)好", "[00:01.00]hello")
    assert len(lyrics.lines) == 1
    line = lyrics.lines[0]
    assert line.start_time == 1.0
    assert line.end_time == 1.8
    assert line.full_text == "你好"
    assert line.translation == "hello"
    assert [w.text for w in line.words] == ["你", "好"]
    assert line.words[0].start_time == 1.0
    assert line.words[1].start_time == 1.25


def test_parse_qrc_text_before_each_tag():
    lyrics = parse_qrc("[1000,800]你(1000,250)好(1250,250)", "[00:01.00]hello")
    assert len(lyrics.lines) == 1
    line = lyrics.lines[0]
    assert line.full_text == "你好"
    assert line.translation == "hello"
    assert [w.text for w in line.words] == ["你", "好"]
    assert line.words[0].start_time == 1.0
    assert line.words[1].start_time == 1.25


KRC_FIXTURE = """[1000,1200]<0,300,0>H<300,300,0>e<600,600,0>llo
[3000,1000]<0,500,0>Wo<500,500,0>rld
[language:eyJjb250ZW50IjpbeyJseXJpY0NvbnRlbnQiOltbIkhlbGxvIl0sWyJXb3JsZCJdXSwidHlwZSI6MX1dfQ==]"""


def test_parse_krc_relative_word_timing_and_embedded_translation():
    lyrics = parse_krc(KRC_FIXTURE)
    assert len(lyrics.lines) == 2
    first = lyrics.lines[0]
    assert first.start_time == 1.0
    assert first.end_time == 2.2
    assert first.full_text == "Hello"
    assert first.translation == "Hello"
    assert len(first.words) == 3
    assert first.words[0].text == "H"
    assert first.words[0].start_time == 1.0
    assert first.words[0].end_time == 1.3
    assert first.words[2].text == "llo"
    assert first.words[2].start_time == 1.6
    assert first.words[2].end_time == 2.2
    second = lyrics.lines[1]
    assert second.start_time == 3.0
    assert second.end_time == 4.0
    assert second.full_text == "World"
    assert second.translation == "World"


def test_decode_embedded_language_track():
    romas, trans = decode_embedded_language_track(KRC_FIXTURE)
    assert trans == ["Hello", "World"]


TTML_SIMPLE = (
    '<tt xmlns="http://www.w3.org/ns/ttml" xmlns:itunes="http://music.apple.com/lyric-ttml-internal" '
    'itunes:timing="Word">'
    "<body><div>"
    '<p begin="00:01.000" end="00:03.000"><span>Hello 你好</span></p>'
    "</div></body>"
    "</tt>"
)


def test_ttml_minimal_parse():
    lyrics = parse_ttml(TTML_SIMPLE)
    assert len(lyrics.lines) == 1
    line = lyrics.lines[0]
    assert line.full_text == "Hello 你好"
    assert line.start_time == 1.0
    assert line.end_time == 3.0
    assert lyrics.is_word_by_word is True


def test_ttml_garbage_is_empty():
    assert len(parse_ttml("<not-ttml/>").lines) == 0


def test_find_translations_does_not_lend_to_nearby_line():
    entries = parse_timed_text_entries("[00:20.00]戊")
    result = find_translations_for_sorted_start_times([20.0, 20.6], entries)
    assert result == ["戊", None]


def test_find_translations_two_lines_starting_together_each_gets_own():
    entries = parse_timed_text_entries("[00:10.00]甲乙\n[00:10.01]丙丁")
    result = find_translations_for_sorted_start_times([10.0, 10.0], entries)
    assert result == ["甲乙", "丙丁"]

    entries2 = parse_timed_text_entries("[00:10.00]甲乙\n[00:10.00]丙丁")
    result2 = find_translations_for_sorted_start_times([10.0, 10.0], entries2)
    assert result2 == ["甲乙", "丙丁"]