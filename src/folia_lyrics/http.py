from __future__ import annotations

import asyncio
from dataclasses import dataclass, field

import httpx

# 各 provider 共用的 HTTP 客户端工厂。CLI 直连（Python 无 CORS 限制）。

DEFAULT_TIMEOUT = 10.0

BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)


def make_client(timeout: float = DEFAULT_TIMEOUT) -> httpx.AsyncClient:
    return httpx.AsyncClient(follow_redirects=True, timeout=timeout)


async def wait_for_timeout(awaitable, timeout_s: float, label: str, fallback, log=None) -> object:
    """给远端 provider 加超时上限，单源超时退化为 fallback，不让一个源卡死整个自动匹配。"""
    if log is None:
        log = print

    async def _run() -> object:
        try:
            return await awaitable
        except Exception as exc:  # noqa: BLE001 - 单源失败不应中断整个流程
            log(f"[autoMatchBestLyric] {label} failed: {exc}")
            return fallback

    try:
        return await asyncio.wait_for(_run(), timeout=timeout_s)
    except asyncio.TimeoutError:
        log(f"[autoMatchBestLyric] {label} timed out after {timeout_s}s")
        return fallback