import pytest

from folia_lyrics.parsers import parse_lrc
from folia_lyrics.parsers.core import (
    attach_interludes,
    find_translations_for_sorted_start_times,
    parse_timed_text_entries,
)
from folia_lyrics.types import Line, LyricData, Word

# 移植 parserCore.test.ts 的关键用例：LRC 解析、间奏插入、译文配对。

SAMPLE_LRC = """[ar:Some Artist]
[ti:Some Title]
[00:12.00]Line 1
[00:13.00]Line 2
[00:20.00]Line 3
"""


def test_parse_lrc_basic():
    parsed = parse_lrc(SAMPLE_LRC)
    metas = [l.full_text for l in parsed.lines]
    assert "Line 1" in metas
    assert "Line 2" in metas
    assert "Line 3" in metas
    times = [l.start_time for l in parsed.lines if l.full_text not in ("......",)]
    assert 12.0 in times
    assert 13.0 in times


def test_parse_lrc_removes_bom():
    parsed = parse_lrc("﻿" + SAMPLE_LRC)
    assert any("Line 1" == l.full_text for l in parsed.lines)


def test_find_translations_matches_by_start_time():
    entries = parse_timed_text_entries("[00:12.50]翻译一\n[00:21.00]翻译三")
    result = find_translations_for_sorted_start_times([12.0, 13.0, 20.0], entries)
    # 21s 译文超出 ±1s 窗口（20.0 + 1.0 = 21.0 是严格小于），不匹配；其余逐行配对
    assert result[0] == "翻译一"
    assert result[2] is None


def test_find_translations_no_cross_line_match():
    # 对唱：两条原文都在 12s 且窗口内只有一条译文 → 只配给最接近的一条（每行最多一条译文）
    entries = parse_timed_text_entries("[00:12.00]翻译A")
    result = find_translations_for_sorted_start_times([12.0, 12.05], entries)
    assert result[0] == "翻译A"
    assert result[1] is None


def test_attach_interludes_inserts_on_gap():
    lines = [
        Line(words=[], start_time=18.0, end_time=19.0, full_text="A"),
        Line(words=[], start_time=30.0, end_time=31.0, full_text="B"),
    ]
    done = attach_interludes(lines)
    assert any(l.full_text == "......" for l in done)


def test_attach_interludes_skips_small_gap():
    lines = [
        Line(words=[], start_time=1.0, end_time=2.0, full_text="A"),
        Line(words=[], start_time=3.0, end_time=4.0, full_text="B"),
    ]
    done = attach_interludes(lines)
    assert not any(l.full_text == "......" for l in done)


def test_parse_lrc_end_time_from_next_line():
    parsed = parse_lrc("[00:10.00]A\n[00:12.00]B")
    real = [l for l in parsed.lines if l.full_text not in ("......",)]
    assert abs(real[0].start_time - 10.0) < 0.01
    assert abs(real[0].end_time - 12.0) < 0.01