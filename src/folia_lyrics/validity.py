from __future__ import annotations

from folia_lyrics.types import LyricData


def has_renderable_lyrics(lyrics: LyricData | None) -> bool:
    return bool(lyrics and lyrics.lines and any(line.full_text.strip() for line in lyrics.lines))