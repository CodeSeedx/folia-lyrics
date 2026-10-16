from __future__ import annotations

# 移植 sourcePriority.ts：来源优先级。用户偏好置顶，其余按 netease → amll → qq → kugou 兜底。

BASE_LYRIC_SOURCE_ORDER: tuple[str, ...] = ("netease", "amll", "qq", "kugou")
DEFAULT_PREFERRED_LYRIC_SOURCE = "qq"
CLI_DEFAULT_PREFERRED_LYRIC_SOURCE = "netease"

VALID_SOURCES: frozenset[str] = frozenset(BASE_LYRIC_SOURCE_ORDER)


def is_lyric_provider_source(value: str | None) -> bool:
    return value in VALID_SOURCES


def build_lyric_source_order(preferred_source: str | None = None) -> list[str]:
    source = (
        preferred_source
        if is_lyric_provider_source(preferred_source)
        else DEFAULT_PREFERRED_LYRIC_SOURCE
    )
    return [source, *[s for s in BASE_LYRIC_SOURCE_ORDER if s != source]]