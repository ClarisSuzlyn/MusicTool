# 分类规则与参数（MusicTool 3.0）

目标：把一首歌分到 `zh / ja / ko / en / other / instrumental / unknown`。核心思路是**先用廉价信号排除，再用音频证据确认**，并且把「纯音乐」当成一等公民，而不是语种识别的副产物。

## 一、文件名规则（不需要模型）

`app/classify/name_rules.py` 按以下顺序短路：

| 信号 | 结果 | 置信度 | 是否必须听音频 |
| --- | --- | --- | --- |
| 白名单精确命中（默认 45 首红歌/军歌） | `zh` | 0.995 | 否 |
| 白名单包含（标题/文件名） | `zh` | 0.97 / 0.95 | 否 |
| 纯音乐标记：BGM、伴奏、Instrumental、Off Vocal、Karaoke、纯音乐、配乐、伴唱 | `instrumental` | 0.99 | 否 |
| 模糊关键词（默认 23 个） | `zh` | 0.93 | 否 |
| 假名 ≥ 2 且无汉字 | `ja` | 0.94 | 否 |
| 含假名但夹汉字 | `ja` | 0.82 | 是 |
| 谚文 | `ko` | 0.95 | 否 |
| 汉字占比 > 30% | `zh` | 0.80（混合）/ 0.70 | 是 |
| 西里尔 / 泰 / 阿拉伯 / 希伯来 / 天城文 | `other` | 0.85 | 否 |
| 希腊字母 | `other` | 0.75 | 否 |
| 纯拉丁（含变音符号或西/法/德/意/葡停用词） | `other` | 0.62–0.66 | 是 |
| 纯拉丁 | `en` | 0.58 | 是 |
| 无法判断 | `unknown` | 0.20 | 是 |

规则只负责「高置信度时直接定案」和「给音频阶段一个先验」。其中 `need_audio=True` 的结果**不会**在标准模式下直接采信。

## 二、音频分析

### 解码与选窗

- FFmpeg 解码为 16 kHz 单声道 float32（不解码整首歌到内存做 Python 循环，RMS 用 NumPy 分帧计算）。
- 0.5 s 一帧算能量；先按有效区间分成若干区，每区以 1–3 s 步长找能量最高的窗口。
- 窗口数：标准 6 个、深度 10 个、极速 1 个；短于 20 s 只取 1 个窗口；接近静音也只取 1 个。
- 窗口间隔 > 2 s，尽量覆盖不同段落而不是相邻重复。

### Whisper 输出

每个窗口记录：`language`、`confidence`、`text`、`no_speech_prob`、`energy`。

- `openai-whisper`：`detect_language` 得到全语言分布（top-1 概率），再以该语言转写一个窗口拿文本与 `no_speech_prob`（按 segment 时长加权）。
- `faster-whisper`：优先 `detect_language`，否则 `transcribe(language=None)` 取 `info.language_probability`。
- 有 GPU 才用 fp16；CPU 强制 fp32（旧版在 CPU 上硬编码 `fp16=True` 是 bug）。
- `meaningful_text` 过滤 "thank you / subscribe / 字幕由…" 等幻觉文本。

### 聚合公式

窗口权重：

```
weight = (0.25 + 0.75 * confidence) * (0.30 + 0.70 * energy / max_energy)
```

- 语种票：`votes[language] += weight`。
- 黑名单语种（默认 `km sn jw si br nn su yo so`）且 `confidence < blacklist_trust(0.80)` 的窗口**不计票**，只记 skipped。
- `mean_confidence`：主语种窗口的加权平均置信度。
- `agreement`：与主语种一致的**有效**窗口数 / 有效语种窗口数。
- `margin`：第一与第二语种的票占比差。

纯音乐评分：

```
conf_term  = 1 - clamp(mean_conf / 0.85)
agree_term = 1 - clamp(agreement)
voice_term = 1 - clamp(voice_ratio)
no_vote    = 1 if total_vote == 0 else 0

score = 0.35*conf_term + 0.20*agree_term + 0.30*voice_term + 0.15*no_vote
```

其中 `voice_ratio` 优先用转录证据：`no_speech_prob < vocal_no_speech(0.60)` 且文本字符数 ≥ 2 的窗口按权重计为人声窗口；没有转录结果时用 `clamp(mean_conf / 0.75)` 估算。

两条强证据门控：

- 明确测到人声比例 ≤ 15% → `score = max(score, 0.68)`（强烈像纯音乐）；
- 人声比例 ≥ 60% → `score = min(score, 0.40)`（强烈像有人声）。

### 决策

```
if score >= thresholds.instrumental:      -> instrumental，confidence = score
elif top and mean_conf >= 0.30:
    language = normalize(top)
    confidence = mean_conf * (0.55 + 0.45 * agreement)
    other 且 mean_conf < other_min(0.60)  -> unknown
    mean_conf < language_confidence       -> 仅提示“建议复核”
    agreement < agreement                 -> 仅提示“建议复核”
else:                                     -> unknown，confidence = min(0.45, score + 0.1)
```

- 时长 < 20 s 时置信度封顶 0.60。
- `yue/wuu/nan/hak/cmn` 归一为 `zh`；其余非主体语种归一为 `other`。

## 三、模式与预设

模式（`classify.mode`）：

| 模式 | 窗口 | 转录校验 | 说明 |
| --- | --- | --- | --- |
| `name` | 0 | 否 | 仅文件名；`need_audio` 的置信度封顶 0.60 |
| `fast` | 1 | 否 | 快速粗分 |
| `standard` | 6 | 是 | 默认 |
| `strict` | 6 | 是 | 同标准，提示更严格（阈值由 preset 控制） |
| `deep` | 10 | 是 | 更多窗口，疑难曲目 |

预设（`classify.preset`）直接覆盖阈值：

| 预设 | instrumental | language_confidence | agreement | margin |
| --- | --- | --- | --- | --- |
| balanced | 0.55 | 0.50 | 0.50 | 0.06 |
| precision | 0.66 | 0.58 | 0.55 | 0.08 |
| recall | 0.46 | 0.44 | 0.40 | 0.04 |
| legacy | 0.60 | 0.55 | 0.45 | 0.05 |

其余阈值：`vocal_no_speech=0.60`、`min_vocal_chars=2`、`short_track_seconds=20`、`blacklist_trust=0.80`、`other_min_confidence=0.60`。

## 四、文件名与音频如何合并

`app/classify/pipeline.py`：

1. 先跑文件名规则。
2. 若模式是 `name` → 直接采用文件名结果（`need_audio` 时置信度封顶并提示）。
3. 若文件名结果 `need_audio=False` 且置信度 ≥ 0.90，且模式为 fast/standard/strict → 直接采用，不再加载模型。
4. 否则跑音频，得到 `decide()` 结果。
5. 若文件名与音频语种一致且文件名置信度 ≥ 0.85 → 置信度 +0.08（封顶 1）。
6. 若强冲突且文件名来自白名单/纯音乐标记且置信度 ≥ 0.95 → 用文件名结果覆盖（例如白名单红歌被识别成日语）。
7. 结果写入 `analyses`，带 `signature`；同签名再次分类时可跳过。

## 五、如何继续调准

- 误判「纯音乐」多：提高 `instrumental` 阈值，或提高 `vocal_no_speech` 让更多窗口算作人声。
- 漏判纯音乐多：降低 `instrumental`，或降低 `vocal_no_speech`。
- 小语种被误判成主体语种：提高 `blacklist_trust`，或扩大 `blacklist`。
- 中/日/韩边界不稳：优先保证音频模式，并增加窗口数（deep）；纯文件名无法区分全汉字日文歌名。
- 用「人工审核」修正若干首后，在「数据报告 → 修正准确率」查看当前判定的真实表现，再决定调哪一侧。
