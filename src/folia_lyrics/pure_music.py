from __future__ import annotations

import re

from folia_lyrics.types import Line

# 纯音乐判定：只认「整行就是纯音乐提示语」且其余行皆为署名/元数据/标题/占位行。

LRC_TAG_RE = re.compile(r"\[[^\]]*]")
WORD_TIMING_TAG_RE = re.compile(r"<[\d:.,\s]*>|\(\d+,\d+,\d+\)")
JSON_LINE_RE = re.compile(r"^\s*\{.*}\s*$")
# Python re 不支持 \p{P}\p{S}，用显式字符集
NOTICE_IGNORED_CHARS_RE = re.compile(
    r"[\s!\"#$%&'()*+,\-./:;<=>?@\[\\\]^_`{|}~"
    r"，。、；：！？·「」『』（）【】《》〈〉“”‘’…—～￥×÷·"
    r"​　]+",
    re.UNICODE,
)

# 制作人员角色关键词（移植 staffCredits 的 STAFF_ROLE_KEYWORDS，保持顺序以便长词优先）
STAFF_ROLE_KEYWORDS = [
    "作词", "作曲", "词", "曲", "编曲", "制作人", "演唱", "吉他", "贝斯", "混音", "母带", "录音",
    "监制", "出品", "策划", "统筹", "设计", "宣传", "运营", "总监", "鸣谢", "工作室", "版权", "发行",
    "艺人统筹", "制作总监", "总顾问", "出品人", "总监制", "战略", "视觉", "资产管理", "总策划",
    "音乐总监", "制作统筹", "音乐版权", "创意顾问", "平面设计", "宣传物料", "黑胶设计", "项目总统筹",
    "艺人协力", "项目协力", "策略行销", "视觉统筹", "媒介", "宣传营销", "联合出品", "协办单位",
    "宣发合作伙伴", "独家短视频平台", "主题歌音乐专辑工作团队", "工作室负责人", "协作", "平面摄影师",
    "海报设计团队", "企划", "和声编写", "画师", "场景画师", "PV底图", "美工", "题字", "视频",
    "人声后期", "PV", "封面", "单曲封面", "单曲封面及标准字设计", "单曲封面摄影", "歌词字幕", "歌手", "原唱",
    "和声", "弦乐", "键盘", "鼓", "制作",
    "Producer", "Composer", "Lyricist", "Arranger", "Vocal", "Guitar", "Bass",
    "Mixing", "Mastering", "Recording", "Arrangement", "Lyrics", "Music",
]

_ESCAPED_ROLE_KEYWORDS = "|".join(map(re.escape, STAFF_ROLE_KEYWORDS))
_KEYWORD_GROUP = f"(?:{_ESCAPED_ROLE_KEYWORDS})"
# 双语字段的英文别名部分（"歌词字幕Subtitles" / "Producer 周杰伦"）
_LATIN_ALIAS = r"(?:\s*[A-Za-z][A-Za-z0-9 .&'/-]*)?"
# 词表锚在冒号前的字段名位置："作词 : 某某" / "词曲：X" / "[混音/母带]：X"
BUILT_IN_STAFF_RE = re.compile(
    rf"^\s*[\[（(【]?\s*{_KEYWORD_GROUP}"
    rf"(?:\s*[/、&+,，·・和]\s*{_KEYWORD_GROUP})*{_LATIN_ALIAS}"
    rf"\s*[\]）)】]?\s*[:：]\s*\S",
    re.IGNORECASE,
)
# "Music by Foo" 这类英文署名
STAFF_BY_PREFIX_RE = re.compile(r"^\s*(?:produced|written|composed|arranged|mixed|mastered|recorded|performed)\s+by\s+\S", re.IGNORECASE)
# 无冒号的署名写法："编曲 某某" / "Music by Foo"，词表项必须是第一个空白前的整段
SPACED_STAFF_RE = re.compile(
    rf"^\s*{_KEYWORD_GROUP}(?:\s*[/、&+,，·・和]\s*{_KEYWORD_GROUP})*\s+\S",
    re.IGNORECASE,
)
# 字段名不会带句号问号等句读符号
COLON_SHAPED_RE = re.compile(r"^[^:：，。！？；…!?]{1,60}[:：]\s*\S")

NOTICE_PREFIX = "(?:[此本](?:首)?(?:歌曲|曲目|作品|乐曲|曲)?[为是]?)?(?:(?:没有|无)(?:填词|歌词)的)?"
PURE_MUSIC_NOTICE_LINE = re.compile(
    f"^{NOTICE_PREFIX}[纯純]音[乐樂]敬?[请請]{'[您你]'}?欣[赏賞]$"
)
HEADER_LINE_RE = re.compile(r"\s[-–—]\s")


def has_netease_pure_music_flag(source: dict | None) -> bool:
    if not source:
        return False
    return bool(
        source.get("pureMusic")
        or (source.get("lrc") or {}).get("pureMusic")
        or (source.get("yrc") or {}).get("pureMusic")
        or (source.get("ytlrc") or {}).get("pureMusic")
        or (source.get("tlyric") or {}).get("pureMusic")
    )


def _split_clean_lyric_lines(text: str | None) -> list[str]:
    if not text:
        return []
    lines = []
    for line in text.replace("﻿", "").splitlines():
        cleaned = re.sub(WORD_TIMING_TAG_RE, "", LRC_TAG_RE.sub("", line))
        cleaned = cleaned.strip()
        if cleaned and not JSON_LINE_RE.match(cleaned):
            lines.append(cleaned)
    return lines


def _is_pure_music_notice_line(line: str) -> bool:
    return bool(PURE_MUSIC_NOTICE_LINE.match(NOTICE_IGNORED_CHARS_RE.sub("", line)))


def _is_credit_role_line(line: str) -> bool:
    return bool(
        BUILT_IN_STAFF_RE.search(line)
        or STAFF_BY_PREFIX_RE.search(line)
        or SPACED_STAFF_RE.search(line)
    )


def _is_colon_shaped(line: str) -> bool:
    return bool(COLON_SHAPED_RE.match(line))


def _is_staff_line(line: str) -> bool:
    return _is_credit_role_line(line) or _is_colon_shaped(line)


def _is_notice_companion_line(line: str) -> bool:
    return _is_staff_line(line) or bool(HEADER_LINE_RE.search(line))


def is_pure_music_lyric_text(text: str | None) -> bool:
    """至少有一行整行是纯音乐提示语，且除此之外只剩署名/元数据/标题/占位行。空文本不算。"""
    has_notice = False
    for line in _split_clean_lyric_lines(text):
        if _is_pure_music_notice_line(line):
            has_notice = True
            continue
        if not _is_notice_companion_line(line):
            return False
    return has_notice


def is_pure_music_lyric_lines(lines: list[Line] | None) -> bool:
    if not lines:
        return False
    return is_pure_music_lyric_text("\n".join(line.full_text for line in lines))