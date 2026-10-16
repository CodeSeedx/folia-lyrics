from __future__ import annotations

from dataclasses import dataclass, field

from folia_lyrics.types import LyricData, SongResult


@dataclass
class ProviderLyricsResult:
    lyrics: LyricData | None
    is_pure_music: bool = False
    source: str | None = None
    song: SongResult | None = None
    main_text: str | None = None
    word_by_word_text: str | None = None
    translation_text: str | None = None
    romanization_text: str | None = None


@dataclass
class AutoMatchResult:
    lyrics: LyricData | None = None
    source: str | None = None
    song: SongResult | None = None
    score: int | None = None
    details: object | None = None
    is_pure_music: bool = False
    matched_lyrics_provider_platform: str | None = None
    failures: list[str] = field(default_factory=list)