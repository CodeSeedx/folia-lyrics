from __future__ import annotations

import re

from folia_lyrics.types import Line, LyricData, Word
from .core import (
    finalize_parsed_lyric_lines,
    find_translations_for_sorted_start_times,
    parse_timed_text_entries,
    sort_by_start_time_if_needed,
)

# [行起始ms,行时长ms](字起始ms,字时长ms,0)字...
LINE_RE = re.compile(r"^\[(\d+),(\d+)\](.*)")
WORD_RE = re.compile(r"\((\d+),(\d+),(\d+)\)([^\(]*)")


def parse_yrc(
    yrc_string: str,
    translation_string: str = "",
    romanization_string: str = "",
    include_interludes: bool = True,
) -> LyricData:
    """网易逐字歌词 YRC：`[行起,行长](字起,字长,0)字`，时间为绝对毫秒。"""
    raw_lines_data: list[dict] = []
    translation_entries = parse_timed_text_entries(translation_string)
    romanization_entries = parse_timed_text_entries(romanization_string)
    raw_lines = yrc_string.replace("﻿", "").splitlines()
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

        words: list[Word] = []
        full_text = ""
        for match in WORD_RE.finditer(rest):
            word_start_ms = int(match.group(1))
            word_duration_ms = int(match.group(2))
            text = match.group(4)
            words.append(
                Word(
                    text,
                    word_start_ms / 1000,
                    (word_start_ms + word_duration_ms) / 1000,
                )
            )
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