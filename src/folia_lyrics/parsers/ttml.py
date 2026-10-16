from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from folia_lyrics.types import Line, LyricData, Word
from .core import (
    build_timed_words,
    finalize_parsed_lyric_lines,
)

TTML_ROOT_RE = re.compile(r"<tt(?:\s|>)", re.IGNORECASE)
# hh:mm:ss.mmm / mm:ss.mmm 均可（Apple 用 mm:ss.mmm）
TTML_TIME_RE = re.compile(r"^(?:(\d+):)?(\d{1,2}):(\d{2})\.(\d{1,3})$")

NS = {
    "tt": "http://www.w3.org/ns/ttml",
    "itunes": "http://music.apple.com/namespace",
    "amll": "https://music.apple.com/lyrics/amll",
}

# 简化命名空间注册：解析时不要求前缀必须绑定上述 URI
ET.register_namespace("tt", NS["tt"])
ET.register_namespace("itunes", NS["itunes"])
ET.register_namespace("amll", NS["amll"])


def parse_ttml_time(value: str | None) -> float | None:
    """TTML begin/end：mm:ss.mmm / hh:mm:ss.mmm / 纯秒字符串。"""
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    m = TTML_TIME_RE.match(value)
    if m:
        hours = int(m.group(1)) if m.group(1) else 0
        minutes = int(m.group(2))
        seconds = int(m.group(3))
        millis = int(m.group(4).ljust(3, "0"))
        return hours * 3600 + minutes * 60 + seconds + millis / 1000
    # 纯秒帧时间
    try:
        return float(value)
    except ValueError:
        return None


def parse_ttml_begin_to_end(begin: str | None, end: str | None) -> tuple[float, float]:
    start = parse_ttml_time(begin) or 0.0
    if end is not None:
        parsed_end = parse_ttml_time(end)
        if parsed_end is not None:
            return start, parsed_end
    return start, start + 5.0


def _get(elem: ET.Element, tag: str) -> str:
    local = tag.split("}")[-1] if "}" in tag else tag
    for child in elem.iter():
        child_local = child.tag.split("}")[-1] if "}" in child.tag else child.tag
        if child_local == local and child.text and child.text.strip():
            return child.text.strip()
    return ""


def parse_ttml(
    ttml_string: str,
    translation_string: str = "",
    romanization_string: str = "",
    include_interludes: bool = True,
) -> LyricData:
    """
    AMLL TTML 最小解析器：提取 <p> 行的 begin + 文本作为逐行 LRC，itunes:timing=""Word"" 标记逐字。

    对于对抗 ruby/和声/音节分组的完整能力，这是一个有意的简化（LRC 文本输出足够）。
    """
    if not ttml_string.strip():
        return LyricData(lines=[], is_word_by_word=False)

    try:
        root = ET.fromstring(ttml_string.strip())
    except ET.ParseError as error:
        print(f"[TTML] parse error: {error}")
        return LyricData(lines=[], is_word_by_word=False)

    root_tag = root.tag.split("}")[-1] if "}" in root.tag else root.tag
    if root_tag.lower() != "tt":
        print("[TTML] Not a TTML root element")
        return LyricData(lines=[], is_word_by_word=False)

    timing_mode = "Line"
    for key, value in root.attrib.items():
        local = key.split("}")[-1] if "}" in key else key
        if local == "timing":
            timing_mode = value

    lines: list[Line] = []
    # 每个 body 下的 <p begin="..."> 文本
    for elem in root.iter():
        local = elem.tag.split("}")[-1] if "}" in elem.tag else elem.tag
        if local != "p":
            continue
        begin = elem.attrib.get("begin")
        end = elem.attrib.get("end")
        if begin is None:
            continue
        start_time, end_time = parse_ttml_begin_to_end(begin, end)
        text = _get(elem, "span")
        if not text:
            text = ""
        if not text.strip():
            continue

        words = build_timed_words(text, start_time, end_time)
        lines.append(
            Line(
                words=words,
                start_time=start_time,
                end_time=end_time,
                full_text=text.strip(),
            )
        )

    lines.sort(key=lambda line: line.start_time)
    is_word_by_word = timing_mode.lower() == "word"

    return LyricData(
        lines=finalize_parsed_lyric_lines(lines, include_interludes),
        is_word_by_word=is_word_by_word,
    )