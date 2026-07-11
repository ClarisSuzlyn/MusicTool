<div align="center">
  <h1 align="center">
    <img src="assets/images/MT_icon.png" alt="MusicTool" width="40" height="40" style="vertical-align: middle;">
    MusicTool 音乐工具集
  </h1>
  <p align="center">一站式歌单比对、格式转换、匹配诊断与批量分类工具</p>
  <p align="center">
    <img src="https://img.shields.io/badge/Python-3.11+-blue.svg" alt="Python">
    <img src="https://img.shields.io/badge/PySide6-6.6.0+-green.svg" alt="PySide6">
    <img src="https://img.shields.io/badge/License-MIT-yellow.svg" alt="License">
    <img src="https://img.shields.io/badge/Platform-Windows-blue.svg" alt="Platform">
  </p>
</div>

---

## 📖 项目简介

**MusicTool** 是一款面向音乐爱好者的桌面工具集，致力于解决歌单管理、音频格式转换、歌曲分类与匹配诊断等日常需求。

# 🎵 MusicTool — 开发说明与致谢

MusicTool 是我写的个人项目，说白了就是个工具，主要给自己用的。初衷很简单，就是想做个歌单列表管理，顺便能快速区分中、英、日、韩这些语言的歌曲。

本人主要是写 Java的（前后端），也写过一点点 C++，这次算是第一次写写 Python 的代码，所以是结合了 AI 进行辅助开发，用了大概一周左右把工具开发完成。歌曲分类的算法策略和阈值调优这些算比较费时间的，Whisper 进行语种识别，但怎么区分"有词歌曲"和"纯音乐"，怎么处理采样人声、短时长歌曲、低置信度窗口这些边界情况，反反复复调了很久。目前用一千多首混杂歌曲测试，模式3+模式4合并后准确率大概在 **98.85%** 左右，够我自己用了。

项目主要是我个人用，所以目前只考虑了 **Windows** 平台，Mac 和 Linux 暂时不搞。代码质量和工程规范说实话一般般，就是个能用的小工具，后续有时间会把打包程序弄好上传。不过大多数情况下也就这样子了，后续再说吧。

算是我第一次进行写开源项目，虽然这个量级我觉得算不上一个项目。
## 🙏 致谢开源项目

另外项目里集成了几个开源项目，特别感谢这些开源的大佬：

- [**kugou-exporter**](https://github.com/Steven-Qiang/kugou-exporter) —— 酷狗歌单导出工具
- [**Kugo-Music-Converter**](https://github.com/skxxxkx666/Kugo-Music-Converter) —— 酷狗加密音频解密转换
- [**GoMusic**](https://github.com/Bistutu/GoMusic) —— 歌单迁移工具
- [**Whisper**](https://github.com/openai/whisper) —— 音频识别模型（base / small）

## 📌 最后

如果有大佬使用遇到问题欢迎提出来，目前工具大体就这样了，后续随缘维护。

---

## ✨ 功能预览

### 🏠 首页

首页展示项目 Banner 和简要介绍，作为各功能模块的入口。

---

### 📋 歌单比对

**歌单对比 & 去重合并工具**

- 支持 **仅歌名匹配** 和 **歌名+歌手匹配** 两种模式
- 自动识别完全重复、独有歌曲、同名不同歌手
- 支持导出合并后的无重复歌单（A独有 + B独有）
- 支持粘贴文本或导入 `.txt` / `.xlsx` / `.csv` 文件
- 歌单格式：`歌曲名 - 歌手`

---

### 📤 歌单导出

**酷狗歌单导出**
- 调用开源工具 `kugou-exporter`，一键启动
- 自动打开浏览器，扫码登录酷狗账号
- 支持导出 JSON / CSV / TXT 格式歌单
- 程序退出时自动检测并提示是否终止工具

**其他平台歌单迁移**
- 跳转至开源工具 `GoMusic` 在线版
- 支持网易云 / 汽水音乐 / QQ音乐 歌单迁移
- 可迁移至 Apple Music / Youtube Music / Spotify 等平台

---

### 🎧 歌曲分类

**直接分类（按语言）**

基于 **Whisper 音频识别模型** 和 **多级判定策略**，自动将歌曲分类为：

| 类别 | 说明 |
|:---|:---|
| 🇨🇳 中文歌曲 | 识别为普通话/粤语等中文语种 |
| 🇬🇧 英语歌曲 | 识别为英语 |
| 🇰🇷 韩语歌曲 | 识别为韩语 |
| 🇯🇵 日语歌曲 | 识别为日语 |
| 🎵 纯音乐 | 无有效人声或语种置信度不足 |
| ❓ 未分类 | 语种不在识别范围内 |
| 🌐 其他歌曲 | 法语、西班牙语、越南语等 |

**三种分类模式**

| 模式 | 说明 | 耗时 |
|:---|:---|:---|
| **快速模式** | 仅基于文件名识别（零耗时，准确率一般） | ⚡ 秒级 |
| **标准模式** | 低置信文件音频校验（推荐，平衡速度与准确率） | 🕐 中等 |
| **严格模式** | 全量文件音频校验（准确率最高，耗时较长） | 🕐 较长 |

**歌单匹配（按文件）**

- 使用歌单文件（`.txt` / `.xlsx` / `.csv`）匹配音乐文件夹
- 支持 **模糊匹配** / **严格匹配** / **去重** 三种模式
- 勾选后批量导出匹配到的歌曲文件

---

#### 🧠 分类策略与判定逻辑（详细说明）

MusicTool 的歌曲分类采用 **"文件名粗筛 + 音频指纹识别 + 多级判定策略"** 的三层架构：

##### 第一层：文件名粗筛

基于文件名中的语种特征（中文字符、日文假名、韩文谚文等）进行初步判断：

| 特征 | 判定 | 置信度 |
|:---|:---|:---|
| 中文字符占比 > 30% | 中文（低置信，需校验） | 65 |
| 日文假名 ≥ 2 个且无中文 | 日语（高置信） | 92 |
| 有韩文谚文 | 韩语（高置信） | 95 |
| 全英文/数字 | 英语（低置信，需校验） | 50 |
| 包含 `(伴奏)`、`(Instrumental)` 等关键词 | 纯音乐 | 100 |
| 匹配白名单（国歌/军歌等） | 中文 | 100 |

**白名单机制**：对于国歌、军歌等特定歌曲，直接判定为中文，不经过音频识别，确保某些内容的正确处理。

##### 第二层：音频识别（Whisper 模型）

对于低置信度的文件，系统会：

1. **音频切片**：将音频按 30 秒窗口切分（最多 5 个窗口）
2. **语种识别**：每个窗口独立进行语种识别，输出语种和置信度
3. **活动检测**：计算 RMS 能量值，过滤静音片段

##### 第三层：多级判定策略

系统综合窗口识别结果，执行以下判定步骤：

| 步骤 | 条件 | 判定 |
|:---|:---|:---|
| **步骤1** | 黑名单语种（km/sn/jw 等）置信度惩罚 | 置信度 × 0.4 |
| **步骤2** | 主次语种占比 ≥ 60% 且 best_conf ≥ 0.7 | 强制判定为有人声 |
| **步骤3** | 活动比例 ≥ 85% 且 best_conf ≥ 0.5 | 辅助判定为有人声 |
| **步骤4** | 活动比例 ≥ 98% 且 best_conf ≥ 0.6 | 跳过高置信度过滤 |
| **步骤5** | 转录校验（best_conf ≥ 0.7 时触发） | 转录文本长度 ≥ 3 字符则判有人声 |
| **步骤6** | 高置信度窗口比例 < 阈值（默认 30%） | 判定为纯音乐 |
| **策略1** | 高置信度比例 ≥ 20% 且 best_conf ≥ 0.7 且活动比例 ≥ 95% | 豁免步骤6，判有人声 |
| **策略5** | 高置信度窗口集中在开头/结尾（≤20%） | 判定为纯音乐（采样防堵） |
| **策略7** | 黑名单语种反否决 | 满足条件时跳过黑名单惩罚 |
| **兜底** | 黑名单语种 + 高置信度 ≥ 30% + best_conf < 0.5 | 判定为纯音乐 |

##### 模式4（纯音乐复核）

对于严格模式判定的纯音乐，模式4 使用 **8 个窗口** 进行复核：

- 窗口数从 5 增加到 8，采样更密集
- 阈值略低（0.55），更敏感
- 可以挽救因采样不足被误判的纯音乐

##### 核心参数（`config.yaml`）

| 参数 | 说明 | 默认值 |
|:---|:---|:---|
| `high_conf_ratio_threshold` | 高置信度比例阈值（步骤6） | 0.30 |
| `high_conf_ratio_exemption` | 豁免阈值（策略1） | 0.20 |
| `best_conf_exemption` | 豁免最佳置信度要求 | 0.70 |
| `active_ratio_exemption` | 豁免活动比例要求 | 0.95 |
| `instrumental_threshold` | 单窗口高置信度阈值 | 0.60 |
| `enhanced_instrumental_threshold` | 模式4 阈值 | 0.55 |
| `max_windows` | 模式3 窗口数 | 5 |
| `enhanced_max_windows` | 模式4 窗口数 | 8 |

---

### 🔄 格式转换

**酷狗加密转换**

- 自动扫描并分类 KGG / KGM / KGMA 加密格式
- 批量播放 KGG 文件，缓存本地 VIP 密钥
- 启动开源工具 `Kugo-Music-Converter` 进行解密
- 解密后音质批量检测

**通用格式转换**

- 支持 MP3 / FLAC / WAV / OGG / M4A 格式互转
- 可调节码率（128k / 192k / 256k / 320k / 无损）
- 支持批量转换，实时显示进度和日志
- 支持取消转换

---

### 🔍 匹配诊断

**匹配诊断工具**

- 解析音乐文件夹，提取三列信息：文件名、歌名+歌手、歌名
- 解析分类文本文件夹，提取相同三列信息
- 自动比对，快速定位不匹配的歌曲
- 支持导出诊断报告（CSV / Markdown）
- 支持仅导出未匹配歌曲

---

### 📊 分析导出

**正确分类管理**

- 从语种文件夹、语种文本（.txt）或数据表（.csv）生成正确分类数据
- 预览正确分类数据，导出文本或数据表

**数据导出**

- 加载正确分类文本，与分类结果合并
- 自动计算准确率、误判数量
- 导出 CSV 或复制 Markdown 表格
- 支持模式3 / 模式4 / 合并(模式3+4) 数据源切换

**策略测试**

- 导入已导出的 CSV 数据表，快速测试不同策略参数
- 可调整：高置信度阈值、豁免阈值、模式4阈值、最佳置信度豁免
- 实时显示准确率和误判列表
- 支持导出策略测试结果 CSV

## 🛠️ 技术栈

| 技术 | 说明 |
|:---|:---|
| **PySide6** | Qt for Python，GUI 框架 |
| **PySide6-Fluent-Widgets** | Fluent Design 组件库 |
| **Whisper (OpenAI)** | 音频识别模型 |
| **SpeechBrain** | 音频处理辅助 |
| **Torch + Torchaudio** | 深度学习框架 |
| **Pandas + OpenPyXL** | 数据处理与 Excel 歌单 |
| **PyYAML** | 配置文件管理 |

---

## 📁 项目结构

```
MusicTool/
├── core/                      # 核心业务逻辑
│   ├── analysis/              # 分析导出模块
│   ├── classify/              # 歌曲分类模块
│   │   ├── audio_classifier.py    # 音频分类核心（Whisper + 判定策略）
│   │   ├── classify_pipeline.py   # 分类流程管理
│   │   └── name_classifier.py     # 文件名粗筛
│   ├── compare/               # 歌单比对模块
│   ├── convert/               # 格式转换模块
│   └── utils/                 # 通用工具函数
├── ui/                        # UI 层
│   ├── controllers/           # 控制器（业务逻辑）
│   ├── pages/                 # 页面定义（纯UI布局）
│   ├── style/                 # 样式常量
│   ├── widgets/               # 可复用组件
│   └── view/                  # 主窗口
├── assets/                    # 资源文件
│   └── images/                # 图片资源
├── tools/                     # 外部工具
│   ├── ffmpeg.exe             # 音频处理依赖（Whisper 需要）
│   ├── kugou_exporter/        # 酷狗歌单导出工具
│   └── kugo_convert/          # 酷狗加密解密工具
├── logs/                      # 日志文件
├── main.py                    # 程序入口
├── config.yaml                # 配置文件
└── requirements.txt           # 依赖清单
```


---

## 🚀 快速开始

### 1. 克隆项目

```bash
git clone https://github.com/ClarisSazlra/MusicTool.git
cd MusicTool
```
### 2. 创建虚拟环境
```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS/Linux
source .venv/bin/activate
```
### 3. 安装依赖
```bash
pip install -r requirements.txt
```
### 4. 运行程序
```bash
python main.py
```

## ⚙️ 配置说明

首次运行会自动生成 `config.yaml` 配置文件：

| 参数 | 说明 | 默认值 |
|:---|:---|:---|
| `kugou_exe_path` | 酷狗安装目录路径（用于 KGG 播放） | 空 |
| `split_file_limit` | 文件分片上限（格式转换） | 300 |
| `classify.model` | Whisper 模型（small / base） | small |
| `classify.device` | 运算设备（auto / cuda / cpu） | auto |
| `thresholds.*` | 分类判定阈值（详见上方分类策略说明） | — |
| `window.*` | 窗口策略参数 | — |
| `whitelist` | 白名单歌曲列表 | — |

---

## 📦 打包

使用 PyInstaller 打包：

```bash
pip install pyinstaller
pyinstaller --onefile --windowed --name MusicTool main.py
```
## 🙏 致谢与开源项目

MusicTool 离不开以下开源项目的帮助，感谢所有维护者与贡献者：

| 项目 | 用途 | 许可证 |
|:---|:---|:---|
| **[PySide6](https://doc.qt.io/qtforpython-6/)** | Qt for Python 框架 | LGPL |
| **[PySide6-Fluent-Widgets](https://github.com/zhiyiYo/PyQt-Fluent-Widgets)** | Fluent Design 组件库 | GPLv3 |
| **[Whisper (OpenAI)](https://github.com/openai/whisper)** | 音频识别模型 | MIT |
| **[SpeechBrain](https://github.com/speechbrain/speechbrain)** | 音频处理工具包 | Apache-2.0 |
| **[Kugo-Music-Converter](https://github.com/skxxxkx666/Kugo-Music-Converter)** | 酷狗加密格式解密工具 | — |
| **[kugou-exporter](https://github.com/Steven-Qiang/kugou-exporter)** | 酷狗歌单导出工具 | — |
| **[GoMusic](https://github.com/Bistutu/GoMusic)** | 歌单迁移工具 | — |
| **[PyYAML](https://github.com/yaml/pyyaml)** | YAML 配置文件解析 | MIT |
| **[Pandas](https://github.com/pandas-dev/pandas)** | 数据处理 | BSD-3-Clause |

---

## 📄 开源协议

MusicTool 使用 **MIT License** 开源，详情请查看 [LICENSE](LICENSE) 文件。

---

## ⭐ Star History

如果这个项目对你有帮助，欢迎点个 Star 支持一下！

[![Star History Chart](https://api.star-history.com/svg?repos=ClarisSazlra/MusicTool&type=Date)](https://star-history.com/#ClarisSazlra/MusicTool&Date)

---

**感谢使用 MusicTool！** 🎵