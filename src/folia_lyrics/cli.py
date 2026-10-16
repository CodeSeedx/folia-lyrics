from __future__ import annotations

import argparse
import asyncio
import json
import sys

from folia_lyrics.automatch import auto_match_best_lyric
from folia_lyrics.lrc_writer import safe_filename, lyric_data_to_lrc
from folia_lyrics.source_priority import VALID_SOURCES

# CLI：folia-lyrics match TITLE ARTIST [--duration MS] [--source SRC] [--prefer word|line] [--out FILE] [--json]
# 退出码：0=已写 LRC；1=无匹配或纯音乐；2=不可恢复错误（参数/IO/未预期异常）。
# 人读输出走 stderr（配合 --json 走 stdout）。

EXIT_SUCCESS = 0
EXIT_NO_MATCH = 1
EXIT_ERROR = 2


def _to_jsonable_song(song) -> dict:
    return {
        "id": song.id,
        "name": song.name,
        "artists": [artist.name for artist in song.artists],
        "album": song.album.name,
        "durationMs": song.duration_ms,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="folia-lyrics",
        description="Online lyrics auto-match CLI: fetch and save LRC lyrics from NetEase / QQ / Kugou / AMLL.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    match_parser = subparsers.add_parser(
        "match",
        help="Fetch lyrics for TITLE by ARTIST and write an LRC file.",
    )
    match_parser.add_argument("title", help="Song title")
    match_parser.add_argument("artist", help="Artist name")
    match_parser.add_argument("--duration", type=int, default=0, help="Song duration in milliseconds (optional)")
    match_parser.add_argument("--album", default=None, help="Album name (optional)")
    match_parser.add_argument(
        "--source",
        choices=sorted(VALID_SOURCES),
        default=None,
        help="Preferred lyric source for this match (default: netease, tries all sources)",
    )
    match_parser.add_argument(
        "--prefer",
        choices=["word", "line"],
        default="word",
        help="Prefer word-by-word (default) or any line-by-line lyrics",
    )
    match_parser.add_argument(
        "--out",
        default=None,
        help="Output LRC file path (default: <title> - <artist>.lrc in current directory)",
    )
    match_parser.add_argument("--json", action="store_true", help="Emit a JSON result to stdout")
    return parser


def _default_out_path(title: str, artist: str) -> str:
    return safe_filename(f"{title} - {artist}") + ".lrc"


def _result_json(result, query: str, out_path: str) -> dict:
    if result.lyrics is None:
        return {
            "query": query,
            "matched": False,
            "isPureMusic": result.is_pure_music,
            "failures": result.failures,
        }
    song = result.song
    return {
        "query": query,
        "matched": True,
        "source": result.source,
        "isPureMusic": False,
        "wordByWord": result.lyrics.is_word_by_word,
        "score": result.score,
        "song": _to_jsonable_song(song) if song else None,
        "file": out_path,
    }


async def run_match(args) -> int:
    query = f"{args.title} - {args.artist}"
    out_path = args.out or _default_out_path(args.title, args.artist)

    try:
        result = await auto_match_best_lyric(
            args.title,
            args.artist,
            args.duration or 0,
            album=args.album,
            preferred_source=args.source,
            prefer=args.prefer,
        )
    except Exception as exc:  # noqa: BLE001
        if args.json:
            print(json.dumps({"query": query, "matched": False, "error": str(exc)}, ensure_ascii=False))
        print(f"[folia-lyrics] Fatal: {exc}", file=sys.stderr)
        return EXIT_ERROR

    if result.is_pure_music:
        if args.json:
            print(json.dumps({"query": query, "matched": False, "isPureMusic": True}, ensure_ascii=False))
        print(f"[folia-lyrics] Matched a pure-music track; no lyrics to write.", file=sys.stderr)
        return EXIT_NO_MATCH

    if result.lyrics is None:
        if args.json:
            print(json.dumps({"query": query, "matched": False, "isPureMusic": False}, ensure_ascii=False))
        print(f"[folia-lyrics] No matching lyrics found for \"{query}\".", file=sys.stderr)
        return EXIT_NO_MATCH

    lrc_text = lyric_data_to_lrc(result.lyrics)
    source = result.source or ""
    try:
        with open(out_path, "w", encoding="utf-8") as out_file:
            out_file.write(lrc_text)
    except OSError as exc:
        if args.json:
            print(json.dumps({"query": query, "matched": False, "error": f"cannot write {out_path}: {exc}"}, ensure_ascii=False))
        print(f"[folia-lyrics] cannot write {out_path}: {exc}", file=sys.stderr)
        return EXIT_ERROR

    if args.json:
        print(json.dumps(_result_json(result, query, out_path), ensure_ascii=False))

    word_text = "word-by-word" if result.lyrics.is_word_by_word else "line-by-line"
    print(
        f"[folia-lyrics] Matched {word_text} lyrics from {source}: "
        f"\"{result.song.name if result.song else ''}\" -> {out_path}",
        file=sys.stderr,
    )
    return EXIT_SUCCESS


def main(argv: list[str] | None = None) -> int:
    if sys.stdout.encoding and sys.stdout.encoding.lower().replace("-", "") != "utf8":
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):  # pragma: no cover - 非文本流
            pass

    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "match":
        return asyncio.run(run_match(args))
    parser.print_help()
    return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())