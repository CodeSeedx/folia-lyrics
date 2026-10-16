from .base import AutoMatchResult, ProviderLyricsResult
from .netease import NeteaseClient, extract_netease_lyric_payload
from .qq import (
    MUSICU_URL,
    QQ_HEADERS,
    fetch_qq_lyrics,
    request_qq,
    search_qq_lyrics,
)
from .kugou import (
    SEARCH_URL,
    SEARCH_OLD_URL,
    LYRIC_SEARCH_URL,
    LYRIC_DOWNLOAD_URL,
    decode_kugou_downloaded_lyric,
    fetch_kugou_lyrics,
    request_kugou,
    search_kugou_lyrics,
    sign_params,
)
from .amll import (
    AMLL_API_BASE_URL,
    build_amll_api_lyrics_url,
    fetch_amll_lyrics_by_id,
    get_amll_api_data,
)

__all__ = [
    "AutoMatchResult",
    "ProviderLyricsResult",
    "NeteaseClient",
    "extract_netease_lyric_payload",
    "MUSICU_URL",
    "QQ_HEADERS",
    "fetch_qq_lyrics",
    "request_qq",
    "search_qq_lyrics",
    "SEARCH_URL",
    "SEARCH_OLD_URL",
    "LYRIC_SEARCH_URL",
    "LYRIC_DOWNLOAD_URL",
    "decode_kugou_downloaded_lyric",
    "fetch_kugou_lyrics",
    "request_kugou",
    "search_kugou_lyrics",
    "sign_params",
    "AMLL_API_BASE_URL",
    "build_amll_api_lyrics_url",
    "fetch_amll_lyrics_by_id",
    "get_amll_api_data",
]