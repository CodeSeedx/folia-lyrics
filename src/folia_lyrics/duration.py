from __future__ import annotations

# 移植 duration.ts：防御性修正误乘 1000 的时长；超过合理时长上限（12h）按 /1000 处理。

MAX_REASONABLE_SONG_DURATION_MS = 12 * 60 * 60 * 1000


def normalize_lyric_match_duration_ms(duration_ms: int | float | None) -> int:
    if not duration_ms or duration_ms <= 0:
        return 0
    duration = int(duration_ms)
    if duration > MAX_REASONABLE_SONG_DURATION_MS:
        return duration // 1000
    return duration