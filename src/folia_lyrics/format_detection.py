from __future__ import annotations

import re


def detect_timed_lyric_format(content: str | None) -> str:
    """识别 LRC / enhanced-lrc / vtt / ttml（移植 formatDetection.ts 的 detectTimedLyricFormat）。"""
    normalized = (content or "").replace("﻿", "").strip()

    if (
        re.search(r"<tt(?:\s|>)", normalized, re.IGNORECASE)
        and (
            "http://www.w3.org/ns/ttml" in normalized
            or "itunes:timing=" in normalized
            or "ttm:agent=" in normalized
            or "ttm:role=" in normalized
        )
    ):
        return "ttml"

    vtt_timing_re = re.compile(
        r"(?:^|\n)\s*(?:\d{2}:)?\d{2}:\d{2}\.\d{3}\s*-->\s*(?:\d{2}:)?\d{2}:\d{2}\.\d{3}",
        re.MULTILINE,
    )
    enhanced_angle_re = re.compile(r"<\d{2}:\d{2}[.:]\d{2,3}>")
    enhanced_bracket_re = re.compile(
        r"(?:^|\n)\s*\[\d{2}:\d{2}[.:]\d{2,3}\][^\[\]\n]+(?:\[\d{2}:\d{2}[.:]\d{2,3}\][^\[\]\n]*)+",
        re.MULTILINE,
    )

    if normalized.startswith("WEBVTT") or vtt_timing_re.search(normalized):
        return "vtt"

    if enhanced_angle_re.search(normalized) or enhanced_bracket_re.search(normalized):
        return "enhanced-lrc"

    return "lrc"


def detect_non_ttml_timed_lyric_format(content: str | None) -> str:
    format_name = detect_timed_lyric_format(content)
    return "lrc" if format_name == "ttml" else format_name


def resolve_explicit_file_timed_lyric_format(file_name: str | None) -> str | None:
    ext_match = re.search(r"\.([^.]+)$", (file_name or "").lower())
    ext = ext_match.group(1) if ext_match else ""
    return {
        "vtt": "vtt",
        "ttml": "ttml",
        "qrc": "qrc",
        "yrc": "yrc",
        "krc": "krc",
    }.get(ext)