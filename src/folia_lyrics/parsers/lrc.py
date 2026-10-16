from __future__ import annotations

from folia_lyrics.types import Line, LyricData, Word
from .core import (
    build_timed_words,
    finalize_parsed_lyric_lines,
    find_translations_for_sorted_start_times,
    parse_simple_timed_text_entry,
    parse_timed_text_entries,
    sort_by_start_time_if_needed,
)


def parse_lrc(
    lrc_string: str,
    translation_string: str = "",
    romanization_string: str = "",
    include_interludes: bool = True,
) -> LyricData:
    """LRC：纯时间戳行级。行时长 = 下一行起时 - 本行起时（末行 5s，按阅读速度封顶）。"""
    lines: list[Line] = []
    raw_entries = []
    raw_entries_sorted = True
    last_start_time = float("-inf")

    for raw_line in lrc_string.replace("﻿", "").splitlines():
        entry = parse_simple_timed_text_entry(raw_line)
        if entry is None or len(entry.text) == 0:
            continue
        if entry.start_time < last_start_time:
            raw_entries_sorted = False
        last_start_time = entry.start_time
        raw_entries.append(entry)

    sorted_entries = sort_by_start_time_if_needed(raw_entries, raw_entries_sorted)
    trans_entries = parse_timed_text_entries(translation_string)
    roma_entries = parse_timed_text_entries(romanization_string)
    translations = find_translations_for_sorted_start_times(
        [e.start_time for e in sorted_entries], trans_entries
    )
    romanizations = find_translations_for_sorted_start_times(
        [e.start_time for e in sorted_entries], roma_entries
    )

    for index, current in enumerate(sorted_entries):
        next_entry = sorted_entries[index + 1] if index + 1 < len(sorted_entries) else None
        duration = next_entry.start_time - current.start_time if next_entry else 5
        estimated_reading_time = len(current.text) * 0.5
        if duration > estimated_reading_time + 2 and duration > 5:
            duration = min(duration, estimated_reading_time + 2)
        end_time = current.start_time + duration

        lines.append(
            Line(
                words=build_timed_words(current.text, current.start_time, end_time),
                start_time=current.start_time,
                end_time=end_time,
                full_text=current.text,
                translation=translations[index],
                romanization=romanizations[index],
            )
        )

    return LyricData(
        lines=finalize_parsed_lyric_lines(lines, include_interludes),
        is_word_by_word=False,
    )