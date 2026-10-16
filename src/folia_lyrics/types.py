from __future__ import annotations

from dataclasses import dataclass, field

# 歌词来源：与 folia 的 LyricProviderSource 一致（netEase / AMLL / QQ / Kugou）
LyricProviderSource = str  # 'netease' | 'amll' | 'qq' | 'kugou'


@dataclass
class Artist:
    id: int | str
    name: str


@dataclass
class Album:
    id: int | str
    name: str
    cover_url: str | None = None


@dataclass
class Word:
    text: str
    start_time: float
    end_time: float


@dataclass
class Line:
    words: list[Word] = field(default_factory=list)
    start_time: float = 0.0
    end_time: float = 0.0
    full_text: str = ""
    translation: str | None = None
    romanization: str | None = None


@dataclass
class LyricData:
    lines: list[Line] = field(default_factory=list)
    is_word_by_word: bool = False
    title: str | None = None
    artist: str | None = None


@dataclass
class SongResult:
    id: int | str
    name: str
    artists: list[Artist]
    album: Album
    duration_ms: int = 0
    kg_hash: str | None = None
    qq_mid: str | None = None
    amll_db_platform: str | None = None
    source: str | None = None
    album_audio_id: int | str | None = None
    aliases: list[str] = field(default_factory=list)


@dataclass
class MatchScoreDetails:
    score: int
    title_score: float
    artist_score: float
    album_score: float
    duration_score: float
    duration_multiplier: float
    title_similarity: float
    artist_similarity: float
    album_similarity: float | None
    title_matched: bool
    artist_matched: bool
    album_matched: bool | None
    duration_matched: bool | None