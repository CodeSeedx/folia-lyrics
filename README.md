# folia-lyrics

从 [folia-major](https://github.com/chthollyphile/folia-major)（Folia 歌词播放器）剥离出来的"在线找歌词"独立 CLI。

跨源自动匹配歌词：**网易云 / QQ / 酷狗 / AMLL**，写出 LRC 文件。逐字歌词（word-by-word）优先于逐行歌词。

## 安装

需要 [uv](https://docs.astral.sh/uv/)（或 Python 3.12+）。

```bash
git clone <repo-url> folia-lyrics && cd folia-lyrics
uv sync
```

## 用法

```bash
uv run folia-lyrics match "晴天" "周杰伦" --duration 269000
uv run folia-lyrics match "千千阙歌" "陈慧娴" --source kugou --json
uv run folia-lyrics match "Believer" "Imagine Dragons" --out believer.lrc
```

选项：

| 选项 | 说明 |
|---|---|
| `--duration MS` | 歌曲时长（毫秒），参与匹配评分 |
| `--album ALBUM` | 专辑名，参与匹配评分 |
| `--source {netease,qq,kugou,amll}` | 首选 source（默认 `netease`）；其余源按固定顺序兜底 |
| `--prefer {word,line}` | 匹配偏好：逐字（默认）或逐行 |
| `--out FILE` | LRC 输出路径（默认 `歌名 - 歌手.lrc`） |
| `--json` | 只向 stdout 输出 JSON 元信息 |

退出码：`0` 已写 LRC；`1` 无匹配或纯音乐；`2` 不可恢复错误。

## 架构

```
src/folia_lyrics/
  cli.py             argparse CLI（match 子命令）
  automatch.py       跨源自动匹配编排（搜索→打分→取词→逐字优先）
  providers/         各 provider 的搜索/取词（netease/qq/kugou/amll）
  parsers/           LRC / YRC / QRC / KRC / TTML(最小) 解析
  decrypt/           QQ 3DES + deflate、酷狗 XOR + deflate 解密
  match_score.py     Jaccard 相似度打分（标题/歌手/专辑 + 时长系数）
  pure_music.py      纯音乐判定
  lrc_writer.py      LRC 序列化
```

匹配策略与 [Folia](https://github.com/chthollyphile/folia-major) 的 `autoMatchBestLyric` 一致：
1. 按"歌名 - 歌手 - 专辑"构造查询，对每个源搜索 top-10 候选
2. 用 Jaccard 字符相似度打分（标题 45 / 歌手 25 / 专辑 30，乘时长系数）
3. 候选须满足：标题相似度 ≥ 0.65 且（歌手或专辑匹配），总分 ≥ 75
4. 逐字歌词立即采用；只有逐行歌词时保留为兜底，继续找逐字版
5. AMLL 不自行搜索，按网易云/QQ 候选的平台 ID 探测 TTML

## 许可证

MIT