from folia_lyrics.pure_music import (
    has_netease_pure_music_flag,
    is_pure_music_lyric_text,
)

# 移植 pureMusic.test.ts：提示语变体、时间戳/标签行、正文含"纯音乐"不算、空文本不算。

PURE_MUSIC_VARIANTS = [
    "纯音乐，请欣赏",
    "纯音乐请欣赏",
    "纯音乐，敬请欣赏",
    "纯音乐，请您欣赏",
    "纯音乐，请欣赏！",
    "此曲为纯音乐，请欣赏",
    "本曲为纯音乐，敬请欣赏",
    "本作品为纯音乐，请欣赏",
    "纯音乐，请欣赏。",
]


def test_pure_music_notice_variants():
    for notice in PURE_MUSIC_VARIANTS:
        assert is_pure_music_lyric_text(notice), f"should detect: {notice}"


def test_pure_music_with_timestamp_lines():
    text = "[00:00.00]纯音乐，请欣赏\n[00:05.00]作词：某人\n[00:06.00]作曲：某人"
    assert is_pure_music_lyric_text(text)


def test_pure_music_krc_split():
    # KRC 拆字后仍是"纯音乐，请欣赏"（真实 KRC 用尖括号 <0,160> 标签）
    text = "[0,2250]纯<0,160>音<160,160>乐<320,160>，<480,160>请<640,160>欣<800,160>赏<960,160>"
    assert is_pure_music_lyric_text(text)


def test_real_lyric_not_pure_music():
    text = "晴天 - 周杰伦\n[00:10.00]故事的小黄花\n[00:13.00]从出生那年就飘着"
    assert not is_pure_music_lyric_text(text)


def test_main_text_mentioning_pure_music_not_pure():
    # 正文提到"纯音乐"不是提示语（无整行提示）
    text = "[00:00.00]这是一首纯音乐风格的作品\n[00:10.00]但我们还是配了歌词"
    assert not is_pure_music_lyric_text(text)


def test_empty_text_not_pure():
    assert not is_pure_music_lyric_text("")
    assert not is_pure_music_lyric_text(None)


def test_netease_pure_music_flag():
    assert has_netease_pure_music_flag({"pureMusic": True})
    assert has_netease_pure_music_flag({"lrc": {"pureMusic": True}})
    assert not has_netease_pure_music_flag({})
    assert not has_netease_pure_music_flag({"lrc": {"lyric": "[00:00.00]x"}})


def test_pure_music_behind_spaced_staff_lines():
    # 无冒号署名（"编曲 某某" / "Music by Foo"）、开头块等（移植 pureMusic.test.ts）
    text = (
        "[00:00.00]编曲 某某\n"
        "[00:01.00]制作人 某某\n"
        "[00:02.00]Music by Foo\n"
        "[00:03.00]纯音乐，请欣赏"
    )
    assert is_pure_music_lyric_text(text)
    assert is_pure_music_lyric_text("[00:00.00]鼓 声音很响\n[00:03.00]纯音乐，请欣赏")
    # "我爱你 很久了" 不是署名 → 有正文行 → 不算纯音乐
    assert not is_pure_music_lyric_text("[00:00.00]我爱你 很久了\n[00:03.00]纯音乐，请欣赏")


def test_pure_music_notice_without_please_enjoy_is_not():
    assert not is_pure_music_lyric_text("[00:00.00]纯音乐")


def test_pure_music_json_metadata_companion():
    text = '{"t":0,"c":[{"tx":"作曲: "}]}\n[00:00.00]某曲 - 某人\n[00:01.00]纯音乐，请欣赏'
    assert is_pure_music_lyric_text(text)