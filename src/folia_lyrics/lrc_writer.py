from __future__ import annotations

import re

from folia_lyrics.parsers import is_interlude_line
from folia_lyrics.types import LyricData, Line

# LRC 写出：mm:ss.cc 时间戳，译文作为相邻 `[ts] 原文` / `[ts] 译文` 两行。

FILE_SAFE_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def format_lrc_timestamp(time_seconds: float) -> str:
    """[mm:ss.cc] 时间戳，cc 为百分秒。"""
    if time_seconds < 0:
        time_seconds = 0.0
    total_seconds = time_seconds
    minutes = int(total_seconds // 60)
    seconds = total_seconds - minutes * 60
    centis = round((seconds % 1) * 100)
    if centis == 100:
        seconds += 1
        centis = 0
        if int(seconds) == 60:
            minutes += 1
            seconds = 0
    return f"{minutes:02d}:{int(seconds):02d}.{centis:02d}"


def safe_filename(name: str, max_len: int = 200) -> str:
    cleaned = FILE_SAFE_RE.sub("_", (name or "").strip())
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    if not cleaned:
        cleaned = "lyrics"
    return cleaned[:max_len]


def format_one_line(line: Line, is_primary: bool = True) -> str:
    timestamp = format_lrc_timestamp(line.start_time)
    if is_primary:
        return f"{timestamp}{line.full_text}"
    return f"{timestamp}{line.translation or ''}"


def serialize_lrc(lines: list[Line], include_interludes: bool = True) -> str:
    """把解析后的行写成 LRC 文本。译文紧跟原行（同一时间戳），间奏行原样输出。"""
    output: list[str] = []
    for line in lines:
        if is_interlude_line(line):
            output.append(f"{format_lrc_timestamp(line.start_time)}......")
            continue
        output.append(format_one_line(line, is_primary=True))
        if line.translation:
            output.append(format_one_line(line, is_primary=False))
    return "\n".join(output) + ("\n" if output else "")


def lyric_data_to_lrc(lyrics: LyricData, include_interludes: bool = True) -> str:
    return serialize_lrc(lyrics.lines, include_interludes)