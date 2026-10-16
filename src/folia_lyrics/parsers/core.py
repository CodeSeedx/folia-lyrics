from __future__ import annotations

from dataclasses import dataclass, field
import re

from folia_lyrics.types import Line, Word

# [mm:ss.cc|ccc] —— LRC 行级时间戳
GLOBAL_LRC_TIME_RE = re.compile(r"\[(\d{2}):(\d{2})[.:](\d{2,3})\]")
# <mm:ss.cc|ccc> —— 增强 LRC 字级时间戳
GLOBAL_ANGLE_TIME_RE = re.compile(r"<(\d{2}):(\d{2})[.:](\d{2,3})>")
LRC_LINE_TIME_RE = re.compile(r"^\[(\d{2}):(\d{2})[.:](\d{2,3})\]")
# 允许一行带多个 LRC 时间戳：[a][b]正文
LEADING_LRC_TAGS_RE = re.compile(r"^((?:\[(?:\d{2}):(?:\d{2})[.:](?:\d{2,3})\])+)(.*)$")
LRC_METADATA_RE = re.compile(r"^\[(ti|ar):([^\]]*)\]$", re.IGNORECASE)
# LX awlrc：1..3 段冒号分隔 + 毫秒小数（非十进制小数，见 parse_awlrc 注释）
AWLRC_LINE_RE = re.compile(r"^\[(\d{1,3}(?::\d{1,3}){0,2})\.(\d{1,3})\](.*)$")
AWLRC_WORD_RE = re.compile(r"<(\d+),(\d+)(?:,\d+)?>([^<]*)")

INTERLUDE_FULL_TEXT = "......"


@dataclass
class TimedTextEntry:
    start_time: float
    text: str
    end_time: float | None = None


@dataclass
class DraftWord:
    text: str
    start_time: float
    end_time: float | None = None


@dataclass
class DraftLine:
    words: list[DraftWord] = field(default_factory=list)
    start_time: float = 0.0
    end_time: float | None = None
    full_text: str = ""


def parse_timestamp(minute: str, second: str, fraction: str) -> float:
    """[mm:ss.cc|ccc] → 秒。fraction 当作十进制小数处理（与 TS parseTimestamp 一致）。"""
    min_ = int(minute)
    sec = int(second)
    ms = float(f"0.{fraction}")
    return min_ * 60 + sec + ms


def parse_metadata_line(line: str, metadata: dict[str, str]) -> bool:
    """[ti:...] / [ar:...] 元数据行，解析后写入 metadata。"""
    m = LRC_METADATA_RE.match(line)
    if not m:
        return False
    key = m.group(1).lower()
    value = m.group(2).strip()
    if key == "ti" and value:
        metadata["title"] = value
    elif key == "ar" and value:
        metadata["artist"] = value
    return True


def build_timed_words(text: str, start_time: float, end_time: float) -> list[Word]:
    """把一行文本按词/字拆成带时间的 Word，时长按权重分配（移植 buildTimedWords）。"""
    duration = max(end_time - start_time, 0.1)
    raw_tokens = [token for token in text.split() if token]
    words: list[Word] = []
    tokens: list[tuple[str, float]] = []
    total_weight = 0.0

    CJK_RE = re.compile(r"[一-龥぀-ヿ가-힯]")
    PUNCT_RE = re.compile(r"[，。！？、：；\"'）]")

    for token in raw_tokens:
        if CJK_RE.search(token):
            for char in token:
                weight = 0.0 if PUNCT_RE.search(char) else 1.0
                tokens.append((char, weight))
                total_weight += weight
        else:
            weight = 1.0 + len(token) * 0.15
            tokens.append((token, weight))
            total_weight += weight

    if total_weight == 0:
        total_weight = 1.0

    active_duration = duration * 0.9
    time_per_weight = active_duration / total_weight
    current_word_start = start_time

    pending: list[Word] = []
    for token, weight in tokens:
        word_duration = weight * time_per_weight
        final_duration = max(word_duration, 0.05)
        pending.append(
            Word(token, current_word_start, current_word_start + final_duration)
        )
        current_word_start += word_duration if weight > 0 else 0.05

    # 末词越界则整体等比缩回 end_time
    if pending and pending[-1].end_time > end_time:
        scale = (end_time - start_time) / (pending[-1].end_time - start_time)
        for word in pending:
            word.start_time = start_time + (word.start_time - start_time) * scale
            word.end_time = start_time + (word.end_time - start_time) * scale

    words.extend(pending)
    return words


def is_interlude_line(line: Line) -> bool:
    return line.full_text == INTERLUDE_FULL_TEXT


def attach_interludes(lines: list[Line]) -> list[Line]:
    """空隙（>3s）与开头（>3s）插入「......」间奏行。"""
    final_lines: list[Line] = []

    def create_interlude(start: float, end: float) -> Line:
        duration = end - start
        word_duration = duration / 6
        inter_words = [
            Word(
                ".",
                start + index * word_duration,
                start + (index + 1) * word_duration,
            )
            for index in range(6)
        ]
        return Line(
            words=inter_words,
            start_time=start,
            end_time=end,
            full_text=INTERLUDE_FULL_TEXT,
        )

    if lines and lines[0].start_time > 3:
        final_lines.append(create_interlude(0.5, lines[0].start_time - 0.5))

    for index, current in enumerate(lines):
        final_lines.append(current)
        next_line = lines[index + 1] if index + 1 < len(lines) else None
        if next_line:
            gap = next_line.start_time - current.end_time
            if gap > 3:
                final_lines.append(
                    create_interlude(current.end_time + 0.05, next_line.start_time - 0.05)
                )

    return final_lines


def finalize_parsed_lyric_lines(
    lines: list[Line], include_interludes: bool = True
) -> list[Line]:
    if include_interludes is False:
        return lines
    return attach_interludes(lines)


def sort_by_start_time_if_needed(items: list, is_sorted: bool) -> list:
    if is_sorted:
        return items
    return sorted(items, key=lambda item: item.start_time)


def lower_bound_by_start_time(entries: list[TimedTextEntry], time: float) -> int:
    low, high = 0, len(entries)
    while low < high:
        middle = (low + high) // 2
        if entries[middle].start_time < time:
            low = middle + 1
        else:
            high = middle
    return low


ALTERNATE_TRACK_MATCH_WINDOW = 1.0


def find_translations_for_sorted_start_times(
    start_times: list[float], entries: list[TimedTextEntry]
) -> list[str | None]:
    """把译文/罗马音条目按行起始时间配给各行（±1s，最近优先，逐行配对，一行一条）。"""
    translations: list[str | None] = [None] * len(start_times)
    if not start_times or not entries:
        return translations

    candidates: list[tuple[float, int, int]] = []
    for line, start_time in enumerate(start_times):
        entry = lower_bound_by_start_time(entries, start_time - ALTERNATE_TRACK_MATCH_WINDOW)
        while (
            entry < len(entries)
            and entries[entry].start_time < start_time + ALTERNATE_TRACK_MATCH_WINDOW
        ):
            diff = abs(entries[entry].start_time - start_time)
            if diff < ALTERNATE_TRACK_MATCH_WINDOW:
                candidates.append((diff, line, entry))
            entry += 1

    candidates.sort(key=lambda item: (item[0], item[1], item[2]))

    line_taken = [False] * len(start_times)
    entry_taken = [False] * len(entries)
    for diff, line, entry in candidates:
        if line_taken[line] or entry_taken[entry]:
            continue
        line_taken[line] = True
        entry_taken[entry] = True
        translations[line] = entries[entry].text

    return translations


def parse_simple_timed_text_entry(line: str) -> TimedTextEntry | None:
    """纯 LRC 行：[mm:ss.xx] 正文 → 条目；无时间戳或空正文返回 None。"""
    m = LEADING_LRC_TAGS_RE.match(line)
    if not m:
        return None
    first_tag = LRC_LINE_TIME_RE.match(m.group(1))
    if not first_tag:
        return None
    text = m.group(2).strip()
    if not text:
        return None
    return TimedTextEntry(
        start_time=parse_timestamp(first_tag.group(1), first_tag.group(2), first_tag.group(3)),
        text=text,
    )


@dataclass
class TimestampMarker:
    time: float
    index: int
    end_index: int


def collect_timestamp_markers(content: str, pattern: re.Pattern[str]) -> list[TimestampMarker]:
    markers: list[TimestampMarker] = []
    for match in re.finditer(pattern, content):
        index = match.start()
        markers.append(
            TimestampMarker(
                time=parse_timestamp(match.group(1), match.group(2), match.group(3)),
                index=index,
                end_index=index + len(match.group(0)),
            )
        )
    return markers


def maybe_build_precise_line_draft(
    content: str, pattern: re.Pattern[str], enabled: bool
) -> DraftLine | None:
    if not enabled:
        return None
    markers = collect_timestamp_markers(content, pattern)
    return build_precise_line_draft(content, markers)


def build_precise_line_draft(content: str, markers: list[TimestampMarker]) -> DraftLine | None:
    """带多个字级时间戳的行 → 按时间戳切分词（未加时间戳的片段并入前一个/后一个）。"""
    if len(markers) < 2:
        return None

    words: list[DraftWord] = []
    full_text = ""

    for index in range(len(markers) - 1):
        current = markers[index]
        next_marker = markers[index + 1]
        segment = content[current.end_index : next_marker.index].replace("\r", "")
        full_text += segment
        if segment.strip():
            words.append(
                DraftWord(segment, current.time, next_marker.time)
            )

    trailing = content[markers[-1].end_index :].replace("\r", "")
    full_text += trailing
    if trailing.strip():
        words.append(DraftWord(trailing, markers[-1].time))

    if not full_text.strip():
        return None

    return DraftLine(
        words=words,
        start_time=words[0].start_time if words else markers[0].time,
        end_time=words[-1].end_time if words else None,
        full_text=full_text,
    )


def parse_timed_text_entries(content: str) -> list[TimedTextEntry]:
    """解析译文/罗马音轨（支持普通 LRC + 字级时间戳行 + 元数据行），按起始时间排序。"""
    entries: list[TimedTextEntry] = []
    metadata: dict[str, str] = {}
    is_sorted = True
    last_start_time = float("-inf")

    raw_lines = content.replace("﻿", "").splitlines()
    for raw_line in raw_lines:
        line = raw_line.strip()
        if not line:
            continue
        if parse_metadata_line(line, metadata):
            continue

        line_tag_match = LRC_LINE_TIME_RE.match(line)
        body = line[line_tag_match.end() :] if line_tag_match else line
        angle_draft = maybe_build_precise_line_draft(body, GLOBAL_ANGLE_TIME_RE, "<" in body)
        bracket_draft = (
            None
            if angle_draft
            else maybe_build_precise_line_draft(line, GLOBAL_LRC_TIME_RE, line.find("[", 1) != -1)
        )
        if angle_draft:
            entry = TimedTextEntry(angle_draft.start_time, angle_draft.full_text, angle_draft.end_time)
        elif bracket_draft:
            entry = TimedTextEntry(bracket_draft.start_time, bracket_draft.full_text, bracket_draft.end_time)
        else:
            entry = parse_simple_timed_text_entry(line)

        if entry is None or not entry.text:
            continue
        if entry.start_time < last_start_time:
            is_sorted = False
        last_start_time = entry.start_time
        entries.append(entry)

    return sort_by_start_time_if_needed(entries, is_sorted)