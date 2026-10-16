from __future__ import annotations

import base64
import json
import re

from folia_lyrics.types import Line, LyricData, Word
from .core import (
    TimedTextEntry,
    build_timed_words,
    finalize_parsed_lyric_lines,
    find_translations_for_sorted_start_times,
    parse_timed_text_entries,
    sort_by_start_time_if_needed,
)

# [行起始ms,行时长ms]<字起始ms(相对行起),字时长ms[,0]>字...
LINE_RE = re.compile(r"^\[(\d+),(\d+)\](.*)")
WORD_RE = re.compile(r"<(\d+),(\d+)(?:,\d+)?>([^<]*)")
LANGUAGE_RE = re.compile(r"\[language:([^\]]*)\]")


def decode_embedded_language_track(krc_string: str) -> tuple[list[str], list[str]]:
    """KRC 的 `[language:base64]` 标签：JSON `{content:[{type,lyricContent:[[...]]}]}`，
    type 0 = 罗马音，type 1 = 译文，逐行对应。"""
    romas: list[str] = []
    translations: list[str] = []
    lang_match = LANGUAGE_RE.search(krc_string)
    if not lang_match:
        return romas, translations

    try:
        clean_b64 = lang_match.group(1).strip()
        while len(clean_b64) % 4 != 0:
            clean_b64 += "="
        decoded = base64.b64decode(clean_b64).decode("utf-8")
        obj = json.loads(decoded)

        def read_track(track_type: int) -> list[str]:
            for item in obj.get("content", []):
                if item.get("type") == track_type:
                    content = item.get("lyricContent", [])
                    if not isinstance(content, list):
                        return []
                    result: list[str] = []
                    for lines_item in content:
                        if isinstance(lines_item, list):
                            result.append("".join(lines_item).strip())
                        else:
                            result.append(str(lines_item).strip())
                    return result
            return []

        romas = read_track(0)
        translations = read_track(1)
    except (ValueError, KeyError, TypeError, json.JSONDecodeError) as error:
        print(f"[Kugou KRC] Failed to decode language tag: {error}")

    return romas, translations


def parse_krc(
    krc_string: str,
    translation_string: str = "",
    romanization_string: str = "",
    include_interludes: bool = True,
) -> LyricData:
    """酷狗逐字歌词 KRC：`[行起,行长]<字起(相对行起),字长>字`，可带内嵌 [language:...] 译文/罗马音。"""
    embedded_roma, embedded_trans = decode_embedded_language_track(krc_string)
    translation_entries = parse_timed_text_entries(translation_string)
    romanization_entries = parse_timed_text_entries(romanization_string)
    raw_lines = krc_string.replace("﻿", "").splitlines()
    raw_lines_data: list[dict] = []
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
            word_start_offset_ms = int(match.group(1))
            word_duration_ms = int(match.group(2))
            text = match.group(3)
            # KRC 字级偏移是相对行起始时间的
            word_start_ms = line_start_ms + word_start_offset_ms
            words.append(
                Word(text, word_start_ms / 1000, (word_start_ms + word_duration_ms) / 1000)
            )
            full_text += text

        # 无字级标签但行内有纯文本时，按整行均匀拆词
        trimmed_rest = rest.strip()
        if not words and trimmed_rest and not trimmed_rest.startswith("[") and not trimmed_rest.startswith("<"):
            words.extend(build_timed_words(trimmed_rest, line_start_time, line_end_time))
            full_text = trimmed_rest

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
    lines: list[Line] = []
    for index, line in enumerate(sorted_raw):
        translation = (
            embedded_trans[index] if index < len(embedded_trans) else None
        )
        romanization = (
            embedded_roma[index] if index < len(embedded_roma) else None
        )
        if translation is None and translation_entries:
            external = find_translations_for_sorted_start_times(
                [line["start_time"]], translation_entries
            )
            translation = external[0]
        if romanization is None and romanization_entries:
            external = find_translations_for_sorted_start_times(
                [line["start_time"]], romanization_entries
            )
            romanization = external[0]

        lines.append(
            Line(
                words=line["words"],
                start_time=line["start_time"],
                end_time=line["end_time"],
                full_text=line["full_text"],
                translation=translation,
                romanization=romanization,
            )
        )

    return LyricData(
        lines=finalize_parsed_lyric_lines(lines, include_interludes),
        is_word_by_word=True,
    )