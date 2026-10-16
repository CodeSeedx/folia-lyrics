from __future__ import annotations

import re

from folia_lyrics.types import Line, LyricData, Word
from .core import (
    TimedTextEntry,
    finalize_parsed_lyric_lines,
    find_translations_for_sorted_start_times,
    parse_timed_text_entries,
    sort_by_start_time_if_needed,
)

# [行起始ms,行时长ms](字起始ms,字时长ms[,0])前文/后文字...
LINE_RE = re.compile(r"^\[(\d+),(\d+)\](.*)")
TAG_RE = re.compile(r"\((\d+),(\d+)(?:,\d+)?\)")
LRC_TAG_RE = re.compile(r"\[(\d{2}):(\d{2})[.:](\d{2,3})\]")


def parse_qrc_track_entries(track: str) -> list[TimedTextEntry]:
    """QRC 译文/罗马音轨（同样带字级标签）；无字级标签时退化为普通 LRC 解析。"""
    if not track.strip():
        return []

    track_lines = parse_qrc(track).lines
    if track_lines:
        return [
            TimedTextEntry(line.start_time, line.full_text)
            for line in track_lines
        ]
    return parse_timed_text_entries(track)


def _timestamp_lrc(track: str) -> list[TimedTextEntry]:
    """把 QRC 行（[ms,ms]...）转成 LRC 行级条目（起时 + 全文），供译文匹配。"""
    entries: list[TimedTextEntry] = []
    for raw_line in track.replace("﻿", "").splitlines():
        m = LINE_RE.match(raw_line)
        if not m:
            continue
        full = m.group(3)
        # 去掉字级标签后的文本
        text = TAG_RE.sub("", full)
        if not text.strip():
            continue
        entries.append(TimedTextEntry(int(m.group(1)) / 1000, text.strip()))
    return entries


def parse_qrc(
    qrc_string: str,
    translation_string: str = "",
    romanization_string: str = "",
    include_interludes: bool = True,
) -> LyricData:
    """QQ 逐字歌词 QRC：`[行起,行长](字起,字长)字`，标签可能出现在字前或字后。

    folia 的 parseQRC 里 `parseQrcTrackEntries` 递归调用自身解析译文轨道，这里同样保留。
    """
    raw_lines_data: list[dict] = []
    translation_entries = parse_qrc_track_entries(translation_string)
    romanization_entries = parse_qrc_track_entries(romanization_string)
    raw_lines = qrc_string.replace("﻿", "").splitlines()
    is_sorted = True
    last_start_time = float("-inf")

    for raw_line in raw_lines:
        line_match = LINE_RE.match(raw_line)
        if not line_match:
            continue
        line_start_ms = int(line_match.group(1))
        line_duration_ms = int(line_match.group(2))
        rest = line_match.group(3)
        line_start_time = line_start_ms / 1000
        line_end_time = (line_start_ms + line_duration_ms) / 1000

        tags: list[tuple[int, int, int, int]] = []  # (startMs, durationMs, tagStart, tagEnd)
        for tag_match in TAG_RE.finditer(rest):
            tags.append(
                (
                    int(tag_match.group(1)),
                    int(tag_match.group(2)),
                    tag_match.start(),
                    tag_match.end(),
                )
            )
        if not tags:
            continue

        # 标签把正文切成若干文本块
        text_chunks: list[str] = []
        cursor = 0
        for _, _, tag_start, tag_end in tags:
            text_chunks.append(rest[cursor:tag_start])
            cursor = tag_end
        text_chunks.append(rest[cursor:])

        prefers_leading = (
            text_chunks[0].strip() and not text_chunks[-1].strip()
        )
        prefers_trailing = (
            not text_chunks[0].strip() and text_chunks[-1].strip()
        )

        words: list[Word] = []
        full_text = ""
        for index, (start_ms, duration_ms, _, _) in enumerate(tags):
            leading_text = text_chunks[index] if index < len(text_chunks) else ""
            trailing_text = (
                text_chunks[index + 1] if index + 1 < len(text_chunks) else ""
            )
            if prefers_leading:
                text = leading_text
            elif prefers_trailing:
                text = trailing_text
            elif trailing_text.strip() and not leading_text.strip():
                text = trailing_text
            elif leading_text.strip() and not trailing_text.strip():
                text = leading_text
            else:
                text = (
                    trailing_text
                    if len(trailing_text) >= len(leading_text)
                    else leading_text
                )
            if not text:
                continue

            words.append(Word(text, start_ms / 1000, (start_ms + duration_ms) / 1000))
            full_text += text

        if words:
            if line_start_time < last_start_time:
                is_sorted = False
            last_start_time = line_start_time
            raw_lines_data.append(
                {
                    "words": words,
                    "start_time": line_start_time,
                    "end_time": line_end_time,
                    "full_text": full_text,
                }
            )

    sorted_raw = sort_by_start_time_if_needed(raw_lines_data, is_sorted)
    translations = find_translations_for_sorted_start_times(
        [line["start_time"] for line in sorted_raw], translation_entries
    )
    romanizations = find_translations_for_sorted_start_times(
        [line["start_time"] for line in sorted_raw], romanization_entries
    )

    lines: list[Line] = [
        Line(
            words=line["words"],
            start_time=line["start_time"],
            end_time=line["end_time"],
            full_text=line["full_text"],
            translation=translations[index],
            romanization=romanizations[index],
        )
        for index, line in enumerate(sorted_raw)
    ]

    return LyricData(
        lines=finalize_parsed_lyric_lines(lines, include_interludes),
        is_word_by_word=True,
    )