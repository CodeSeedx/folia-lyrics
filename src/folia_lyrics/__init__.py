"""folia-lyrics: 在线歌词自动匹配 CLI（从 folia-major 剥离）。"""

__version__ = "0.1.0"

from folia_lyrics.automatch import auto_match_best_lyric, select_best_candidate
from folia_lyrics.cli import main
from folia_lyrics.lrc_writer import lyric_data_to_lrc, serialize_lrc
from folia_lyrics.types import (
    Album,
    Artist,
    Line,
    LyricData,
    LyricProviderSource,
    SongResult,
    Word,
)

__all__ = [
    "auto_match_best_lyric",
    "select_best_candidate",
    "main",
    "lyric_data_to_lrc",
    "serialize_lrc",
    "Album",
    "Artist",
    "Line",
    "LyricData",
    "LyricProviderSource",
    "SongResult",
    "Word",
    "__version__",
]