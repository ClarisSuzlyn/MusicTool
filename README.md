# MusicTool 3.0

本地优先的**音乐库语种整理工具**：扫描音乐目录，按「中文 / 日语 / 韩语 / 英语 / 其他语种 / 纯音乐」判定并分拣，附带人工审核、歌单比对、格式转换、品质分析与报告导出。

界面是全新的 **Aurora Glass** 极光玻璃拟态桌面应用：Python 后端 + WebView2 渲染，无 Electron、无 Node 构建、无 PySide6。

![概览](docs/shot-dashboard.png)

浅色主题（标题栏右侧日月按钮切换）：

![浅色概览](docs/shot-light.png)

---

## 为什么重写

旧版（本地 `legacy/` 归档，不随仓库发布）能跑，但存在几类结构性问题：

- PySide6 + qfluentwidgets + QSS 手写界面，样式分散、难以做出现代视觉效果；
- 9 个 controller 里堆业务逻辑，`classify_direct.py` 单文件 35 KB，界面与算法互相耦合；
- 捆绑约 230 MB 的第三方酷狗/FFmpeg 二进制，`ui/common/index.html` ；
- 打包后配置写入 `_MEIPASS` 临时目录，重启即丢；
- 若干确凿 bug：源码中文字符串被双重编码成乱码（`未知歌手` 永远匹配不上）、CPU 上强制 `fp16=True`、检查模型存在时触发下载、分类结束后把引擎置空再访问等。

3.0 的做法是**彻底重写**，而不是继续修补：保留「文件名规则 + Whisper 语种识别 + 多窗口投票 + 纯音乐判定 + 人工修正」这套被验证有效的思路，把实现、参数与界面全部重做。

---

## 功能

| 模块 | 说明 |
| --- | --- |
| 音乐库 | 递归扫描、元数据/封面读取、增量索引、缺失文件标记、筛选/排序/分页、批量选择 |
| 智能分类 | 5 种模式（文件名速判 / 极速 / 标准 / 严格 / 深度），4 套判定预设，能量选窗、多窗口投票、纯音乐评分、黑名单降权、转录校验 |
| 人工审核 | 低置信度优先队列，一键修正，修正永久覆盖自动判定，可撤销；修正会自动记入独立人工分类库 |
| 人工分类库 | 按「歌名 + 歌手」精确匹配的持久判定库，支持备注、编辑、删除、批量应用到音乐库；清空音乐库不会清除，分类时优先命中，避免重复分析 |
| 歌单生成 | 直接读取一个音乐文件夹（不需要入库），按「歌手 - 歌名 / 歌名 - 歌手 / 只要歌名 / 自定义模板」生成列表，导出 TXT / CSV / Excel / Word / Markdown，可选 1. 2. 序号、保留扩展名、读标签、去重；预览不限 300 首 |
| 歌单工具 | 与文件夹/TXT 歌单比对，或让两个自选歌单互比（可导入 txt/m3u）；可把匹配到的文件一键提取到新目录并按模板重命名；按语种/歌手/批次复制或移动 |
| 格式转换 | FFmpeg 批量转 MP3 / FLAC / WAV / M4A / OPUS / OGG；来源可选「音乐库选中」或任意本地文件夹（不必先入库），可保留目录结构 |
| 解码工具箱 | 检测并启动 Kugo-Music-Converter / kugou-exporter / GoMusic；支持在应用内下载/续传/校验工具，盘点 .kgm / .kgg / .ncm / .mflac 等加密文件 |
| 数据报告 | 语种分布、置信度分段、人工修正准确率、CSV / JSON / Markdown 导出 |
| 设置 | 目录、输出、模型、阈值、语种与规则、外观；保存即生效并生成新的分类签名 |
| 主题 | 深色 Aurora（默认）/ 浅色 Paper 两套主题，标题栏日月按钮切换并记忆选择 |

### 分类模式

| 模式 | 需要模型 | 行为 |
| --- | --- | --- |
| 文件名速判 | 否 | 只跑文件名/标题规则，不加载模型；适合先粗分 |
| 极速扫描 | 是 | 每首只取 1 个窗口，不做转录校验 |
| 标准分析 | 是 | 默认 4 个窗口，逐窗语言分布 + 转录校验 + 纯音乐评分（推荐） |
| 严格复核 | 是 | 默认 6 个窗口，提高置信度/一致度门槛并转录校验，适合终审 |
| 深度复核 | 是 | 默认 10 个窗口，重新采样更多片段，最慢也最准，适合疑难曲目 |

耗时参考（GTX 1660 Ti 6GB + `small` + fp16，1248 首、单曲约 3.5 分钟）：文件名速判秒级；极速扫描约 2 秒/首，约 40 分钟；标准模式默认 4 个窗口并做转录校验，约 15 秒/首，1248 首约 **5 小时**；严格 6 个窗口约 20 秒/首，深度 10 个窗口约 35 秒/首。窗口数可在设置里改，短歌自动降为 3 个、超短 1 个。

### 判定流程

1. **文件名规则**：白名单精确/模糊命中、纯音乐标记（BGM / 伴奏 / Instrumental / Off Vocal…）、假名、谚文、汉字、西里尔/泰/阿拉伯等文字系统。
2. **能量选窗**：解码为 16 kHz 单声道，按 0.5 s 帧计算 RMS，把歌曲分区后挑能量最高的片段，避开前奏/间奏/静音。
3. **逐窗识别**：Whisper 给出语种概率分布与 `no_speech_prob`；GPU 自动使用 fp16，CPU 强制 fp32。
4. **后验聚合**：按置信度与能量加权投票；低置信度的黑名单语种不计票；计算一致度、领先幅度与「有声窗口比例」。
5. **纯音乐评分**：综合置信度、一致度、有声比例与是否完全没有语种票；转录明确无人声时给出强证据。
6. **决策**：纯音乐分 ≥ 阈值 → `instrumental`；否则取主语种，低置信度/低一致度降级为 `unknown`，短曲限制最高置信度。
7. **人工修正**：写入 `corrections` 表，永远覆盖自动结果，并可作为诊断真值。

参数都可在「设置 → 分类与阈值」调整，也可用预设一键切换：

- `balanced` 均衡（默认）
- `precision` 高精度（更难被判为纯音乐/语种，漏判换误判）
- `recall` 高召回（更愿意给出结论）
- `legacy` 旧版兼容（接近旧项目 0.6/0.55/0.45 的门槛）

---

## 歌单生成与模糊提取

「歌单与分拣」页有四个能力：

- **歌单生成**：选一个音乐文件夹，直接读取标签/文件名，按模板生成列表。模板可选「歌手 - 歌名 / 歌名 - 歌手 / 只要歌名 / 自定义」，支持 `{artist}`、`{title}`、`{album}`、`{filename}`、`{ext}`、`{index}`；可勾选「添加序号 1. 2.」、保留扩展名、去重、只读文件名（不碰标签）、包含子目录。导出 TXT（UTF-8 BOM，播放器直接认）、CSV、Excel、Word、Markdown。预览后点「返回设置」可继续修改。
- **歌单比对**：把文件夹或粘贴的 TXT 当参考歌单，和音乐库做模糊匹配（同标题+同歌手 > 同标题 > 标题包含），列出匹配/缺失/多余。
- **双歌单互比**：左右各选一个文件夹或导入 txt/m3u，直接比较两份歌单的交集与各自独有曲目；匹配支持「歌手 - 歌名」和「歌名 - 歌手」顺序相反的情况。
- **提取匹配文件**：比对后把命中的曲目复制或移动到一个新目录（按模板命名、自动避免重名），就是「按歌单挑歌」的完整闭环。模板里 `{artist}`/`{title}` 等只影响磁盘上的新文件名。

歌单生成不需要先把音乐入库，适合先快速整理一份「歌手 - 歌名」清单；要比对/提取时才需要扫描音乐库。

---

## 分类任务控制

- 分类运行中可以「暂停」：当前歌曲会先完整处理并保存，随后停下；暂停会释放 GPU 上的 Whisper 模型，继续时自动重新加载。
- 暂停后按钮变为「继续分类」，也可以直接「取消」；取消会等当前窗口结束，已写入结果保留。
- 分类任务运行或暂停期间，保存设置、增删音乐目录、清空音乐库、重新扫描、切换模型都会提示先取消任务，避免边跑边改导致结果不一致。

## 人工分类库

「人工分类库」是一个独立于音乐库索引的持久判定表，按**歌名 + 歌手**（NFKC、忽略大小写和多余空格）精确匹配：

- 在「人工审核」里点任意修正，会自动写入一条人工记录，并保存备注；
- 也可以在「人工分类库」里手动新增、编辑、删除，或直接「应用到我库」把已有记录批量写成当前曲目的逐曲修正（可在「已修正」里复核或撤销）；
- 下次分类会先查人工库，命中后直接采用人工判定（来源 `manual-library`），不再跑文件名/音频；
- 「清空库」只删除索引、分析和逐曲修正，**不会删除人工分类库**；
- 清空人工库需要二次确认，删除后不可恢复。

## 快速开始

要求：Windows 10/11、Python 3.10+（开发环境为 3.12）、WebView2 Runtime（Win11 自带）。

```powershell
cd P:\DSAI-Workspace\MusicTool
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

只想用浏览器看界面 / 调试：

```powershell
.\.venv\Scripts\python.exe main.py --web --port 8731
# http://127.0.0.1:8731/
```

`main.py` 默认打开的是 **WebView2 桌面窗口**（无边框、可通过边缘拖动缩放、双击标题栏最大化、原生最小化/最大化/关闭、原生目录选择），不是浏览器标签页；`--web` 只是为了调试和截图。窗口最小尺寸 1180×720（约 1.64 的常规窗口比例）；关闭时会记住窗口大小，下次启动恢复并夹取到当前屏幕，最大化按钮可再次点击还原；**每次启动都会居中到当前屏幕工作区**，不会继承上次的偏移位置。窗口创建失败时才自动回退系统浏览器。

窗口右上角的 × 会关闭窗口并停掉本地服务；侧栏底部的「退出应用」作用相同。如果用 `--web` 在浏览器里调试，关标签页不会自动停服务，请点「退出应用」或回到控制台按 Ctrl+C。解码工具箱启动的外部工具可在卡片上点「停止」，避免后台一直运行。

**浏览器模式也能选本地文件夹**：浏览器出于安全限制不会把绝对路径交给网页，因此「选择目录」由本机后端调用 Windows 原生文件夹对话框，选完再把路径交给后端扫描；如果对话框被浏览器挡住，还可以直接在设置页粘贴路径。程序只允许同一数据目录运行一个实例，重复启动会提示先关闭旧窗口，避免旧端口造成 `501 Unsupported method ('POST')`。

### 启用音频识别（GPU 推荐）

纯文件名模式不需要任何模型。要做语种识别与纯音乐判定，安装可选依赖：

```powershell
# 1) CUDA 版 PyTorch（本项目已在 GTX 1660 Ti + 驱动 610.88 上验证 cu124）
.\.venv\Scripts\python.exe -m pip install torch==2.6.0 torchaudio==2.6.0 --index-url https://download.pytorch.org/whl/cu124

# 如果官方源下载卡住（TLS EOF/长时间 0%），改用镜像下载 wheel 后本地安装：
# https://mirrors.aliyun.com/pytorch-wheels/cu124/

# 2) Whisper
.\.venv\Scripts\python.exe -m pip install -r requirements-ml.txt
```

- 首次分类会提示下载所选模型（`base` / `small` / `medium`…）到 `%APPDATA%\MusicTool\models`，也可在设置里改目录或提前放置 `.pt` 文件；下载支持断点续传、暂停/继续和取消；界面显示进度、速度与剩余时间，取消或退出时会删除未完成的临时文件。
- 有 NVIDIA 显卡时 `device=auto` 自动用 CUDA + fp16；没有则 CPU + int8/fp32。
- 想用更快的 `faster-whisper`：`pip install faster-whisper`，并把「模型与识别 → 后端」设为 `faster-whisper`。

### 模型下载与目录

设置 →「模型与识别」会列出 tiny/base/small/medium/large-v3 及本机缓存状态。未缓存时可以直接点「下载此模型」，后台任务完成后再开始分类；也可以在保存设置或点「开始分类」时按提示下载。模型目录默认 `%APPDATA%\MusicTool\models`，可改到其他盘；`--web` 浏览器模式与桌面窗口都支持用系统对话框选择目录。

### 音乐库操作

音乐库页头显示当前扫描目录；「全选筛选结果」会选中当前筛选下的全部曲目（不是只选当页），「清空库」只删除索引和判定，不会删除磁盘文件；添加目录后会自动开始扫描。批量栏的“分类选中 / 分拣 / 转换 / 清空”分别对应：只分析勾选曲目、按语种复制或移动勾选曲目、把勾选曲目交给 FFmpeg 转码、取消勾选。

### 数据位置

| 内容 | 路径 |
| --- | --- |
| 配置 | `%APPDATA%\MusicTool\config.yaml` |
| 数据库 | `%APPDATA%\MusicTool\music.db` |
| 封面缓存 | `%APPDATA%\MusicTool\covers\` |
| 日志 | `%APPDATA%\MusicTool\logs\app.log` |
| 模型 | `%APPDATA%\MusicTool\models\`（可改） |
| 报告 | `%APPDATA%\MusicTool\reports\` |

设置环境变量 `MUSICTOOL_HOME` 可整体迁移（测试即用此方式隔离）。

---

## 仓库内容与第三方引用

本仓库只提交源码、测试和文档，**不提交**以下内容：

- `.venv/`、`legacy/`、`tools/`、`__pycache__/`、`.pytest_cache/`（见 `.gitignore`）；
- FFmpeg、Whisper 模型 `.pt`、酷狗转换器/导出器二进制；
- 运行时数据库、日志、导出歌单和测试音频。

需要这些时按文档安装或下载，放到本地对应目录即可。

GitHub 的 `@项目名` 只是提及用户/组织，**不会自动拉取代码或 release**。正确做法是文档链接 + 包管理器依赖 + 官方 Releases（需要源码复用时用 submodule/fork）。本项目的第三方来源、许可证和感谢名单见 [`docs/CREDITS.md`](docs/CREDITS.md)；上游工具的版本与更新方式见 [`docs/UPSTREAMS.md`](docs/UPSTREAMS.md)。

打包与分发体积方案见 [`docs/PACKAGING.md`](docs/PACKAGING.md)。

## 项目结构

```
MusicTool/
├─ main.py                 # 启动器：本地 HTTP 服务 + pywebview 窗口
├─ app/
│  ├─ config.py            # 默认配置、预设、旧配置迁移、分类签名
│  ├─ models.py            # Track / Analysis / NameResult
│  ├─ store.py             # SQLite（WAL、线程本地连接、人工修正优先视图）
│  ├─ library.py           # 扫描、元数据、封面、文件名解析
│  ├─ media.py             # FFmpeg 定位与音频解码
│  ├─ api.py               # 所有业务动作（被 HTTP 与 pywebview 共用）
│  ├─ server.py            # stdlib ThreadingHTTPServer + JSON API
│  ├─ bridge.py            # 窗口控制 / 打开文件 / 浏览器外链
│  ├─ classify/
│  │  ├─ engine.py         # Whisper 懒加载、GPU 检测、窗口规划、单曲分析
│  │  ├─ scoring.py        # 多窗口聚合与纯音乐/语种决策
│  │  ├─ name_rules.py     # 文件名/标题规则
│  │  ├─ scripts.py        # Unicode 文字系统统计
│  │  ├─ langs.py          # 语种代码与显示名
│  │  └─ pipeline.py       # 作业编排、跳过已分析、结果落库
│  └─ services/            # compare / organize / convert / diagnose / report / playlist / toolbox
├─ web/                    # 前端：原生 ES Modules + CSS，无构建步骤
│  ├─ index.html
│  ├─ styles.css           # Aurora Glass 设计系统（深色 + 浅色主题）
│  └─ js/{app,store,util}.js + views/*.js
├─ tools/ffmpeg.exe        # 转码/解码（可选，不入库）
├─ legacy/                 # 旧版代码，仅作参考，不参与运行（不入库）
├─ tests/                  # pytest
└─ docs/                   # 截图与设计/分类/市场/GitHub 说明
```

### 架构要点

- **单一业务入口** `app/api.py`：HTTP 路由只做参数转交，桌面桥接与浏览器共用同一套动作。
- **后台作业** `JobManager`：扫描/分类/复制/转换都是可轮询、可取消的 Job；前端自适应轮询（运行中约 1.2 s，空闲 4–5 s，页面隐藏时暂停），且仅在进度变化时重绘。
- **前端零构建**：ES Modules + 字符串模板 + 事件委托，`web/` 直接被服务端静态托管，改完刷新即可。
- **配置与数据库不再进打包临时目录**。
- **旧参数可迁移**：如果本地存在 `legacy/config.yaml`，首次启动会尝试读取它的音乐目录、输出目录、模型、白名单等。
- **性能取舍**：界面用半透明渐变模拟玻璃拟态，不使用 `backdrop-filter`（WebView2/Chromium 下全屏模糊是滚动卡顿的主因）；极光背景只在合成层做慢速位移。

---

## 市场调研结论

调研时间：2026-11。结论：**没有找到与本项目定位完全重合的桌面软件**。

| 产品 | 形态 | 能力 | 与本项目差异 |
| --- | --- | --- | --- |
| SONOTELLER | 云端 SaaS | 歌词/音频分析、语种、内容分级 | 需上传，无本地批量分拣/纯音乐工作流 |
| music-classifier-cleaner | Python CLI | 按 MusicBrainz 流派分类、写语言标签 | 依赖在线元数据，不做音频语种识别 |
| Music-Organizer-with-Auto-Metadata-Fixing | 脚本 | 波斯语/英语/阿拉伯语分目录、元数据修复 | 语种覆盖窄，无 GUI/审核/GPU |
| Evertag | iOS App | 标签编辑（含 language 字段） | 手工为主，不分析音乐库 |
| Spotify-AI-Organizer | 云端 | AI 歌单整理 | 绑定 Spotify，非本地文件 |
| Buzz | 桌面 | Whisper 转写，含语言检测 | 面向转录，不是音乐库语种分类/分拣 |
| 旧版 MusicTool | PySide6 桌面 | 文件名+Whisper 分类、歌单、转换、诊断 | 本项目的前身 |

差异点：**本地离线 + 音频语种识别 + 纯音乐判定 + GPU + 人工修正闭环 + 歌单比对/分拣 + 报告** 的组合，市面产品没有同时覆盖。因此继续自研是合理的。

详见 [`docs/MARKET.md`](docs/MARKET.md)。

---

## 解码工具箱（上游开源项目）

旧版的酷狗解密和歌单导出依赖三个开源项目。新版没有把它们的代码复制进来（Go/Wails 体积大，且 KGG 解密是 GPL 代码），而是做了「检测 + 启动器 + 加密文件盘点」，在「解码工具箱」页面统一管理：

未安装时卡片上会显示「下载」：程序自动创建 `%APPDATA%\MusicTool\tools\` 并下载固定版本，支持断点续传、暂停/继续、取消和 SHA-256 校验。GitHub 直连慢时请开启代理/VPN，也可以手动把 EXE 放进对应目录。

| 工具 | 版本 / 形态 | 用途 | 集成方式 |
| --- | --- | --- | --- |
| [Kugo-Music-Converter](https://github.com/skxxxkx666/Kugo-Music-Converter) | v0.6.1 · GPL-3.0 · 单 EXE | KGG/KGM/KGMA/VPR/NCM/KWM/MFLAC/MGG/QMC 解密转码 | 启动桌面程序（`tools/kugo-converter/`） |
| [kugou-exporter](https://github.com/Steven-Qiang/kugou-exporter) | v1.1.1 二进制；v2.0.0 仅源码 · MIT | 导出酷狗歌单为 XiaoMusic/JSON/CSV | 启动本地 Web（`http://127.0.0.1:3000`） |
| [GoMusic](https://github.com/Bistutu/GoMusic) | 在线版 · MIT | 多平台歌单导出为文本，便于迁移 | 打开官方在线版 |

说明：

- Kugo-Music-Converter v0.6.1 内置的 `unlock-music` 引擎是 Go 代码，Python 重写既不稳定也不合适；直接用官方程序最稳。
- kugou-exporter 的 v2.0.0 没有发布二进制，仓库要求 Node 24 + pnpm 自行构建；项目保留最后一个官方 v1.1.1 二进制，页面会标注这一点。
- KGG/KGM/KGMA 的解密能力取决于酷狗客户端版本、登录账号和当前 VIP 权限。`%APPDATA%\KuGou8\KGMusicV3.db` 存在只是必要条件（页面会自动检测），**不代表权限仍有效**；VIP 过期或换账号后可能解密失败，这是上游工具/账号权限决定的，本项目不会绕过。
- VPR/NCM/KWM 等格式不依赖酷狗数据库；QQ 音乐 MFLAC/MGG 需要登录的 QQ 音乐客户端联网取 ekey。
- 所以解码工具箱是“可选增强”，不承担项目主流程；即使完全不解密，扫描、分类、审核、分拣、转码（普通 mp3/flac）、报告都不受影响。
- 二进制放在 `tools/`（已在 `.gitignore` 中排除），不会把几十 MB 的可执行文件提交到仓库；换机时重新放入即可。

---

## 测试

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

覆盖：文件名规则、文字系统统计、多窗口聚合/纯音乐决策、歌单比对、歌单生成/导出/双歌单互比/按歌单提取、任意文件夹转换、SQLite 人工修正优先级、独立人工分类库（含清空音乐库后保留、分类短路）、任务历史清理、扫描缺失标记、分拣目标路径、解码工具箱检测与加密文件盘点、原生目录对话框、HTTP keep-alive 请求体、模型目录与下载校验（54 个用例）。

真实音乐库（1,082 首、26 GB）的扫描与文件名速判结果见 [`docs/REAL-TEST.md`](docs/REAL-TEST.md)：

- 文件名速判：778 / 1,082 = **71.9%**（纯音乐仅 7.1%，说明必须开音频）。
- 音频分层抽样（22 首、GTX 1660 Ti + small）：18 / 22 = **81.8%**，纯音乐 3 / 4。
- 全库音频分析预计 6–8 小时（1660 Ti），建议先用「未分析」范围小批量试跑。

---

## 从旧版迁移

旧代码整体移动到 `legacy/`，不删除：

- `legacy/ui`、`legacy/core`、`legacy/config.yaml`、`legacy/main.py` 等仅作参考；
- 新版不会导入旧 `core/`；酷狗导出/转换器改为「解码工具箱」里的外部启动器（新二进制见 `tools/kugo-converter/`、`tools/kugou-exporter/`），旧二进制仍留在 `legacy/tools-kugou/` 备查。
- 旧配置中的音乐目录、输出目录、模型、白名单会在首次启动时自动尝试迁移。

## 已知限制

- 仓库体积：当前源码+文档约 4 MB；本机约 5 GB 来自 `.venv`（4.7 GB，含 CUDA torch）、`tools`（172 MB）、`legacy`（133 MB），这些都已写进 `.gitignore`。上传 GitHub 的步骤和克隆后补依赖的方法见 [`docs/GITHUB.md`](docs/GITHUB.md)。
- 纯音乐判定无法做到 100%：带人声采样/念白的器乐、气声演唱、超短片段仍可能误判，建议用「人工审核」兜底。
- 文件名只有汉字时（如日文歌名全汉字）无法仅凭文件名区分中/日，必须跑音频模式。
- 中文（普通话/粤语）、日语、韩语之外的语种统一归入「其他语种」，不细分。
- 已提供 **Lite 便携 zip（约 67 MB）** 与 **安装程序（约 50 MB）**；见 [GitHub Releases](https://github.com/ClarisSuzlyn/MusicTool/releases)。安装包只带 FFmpeg，不含 torch/Whisper/模型/CUDA；文件名速判、扫描、歌单、转码可用，音频语种识别需要后续的 ML 增强包（或开发者自行安装 requirements-ml）。

## 许可

以 MIT 发布，见仓库根目录 `LICENSE`；第三方依赖许可见 `docs/CREDITS.md`。










