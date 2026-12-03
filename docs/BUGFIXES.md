# Bug 分析与修复记录

本文分两部分：旧版（`legacy/`）已确认的问题，以及本次重写过程中实际踩到并修掉的缺陷。后者都有代码或测试验证，而不是“看起来可能有问题”。

## 一、旧版已确认的问题

### 1. 源码中文字符串被双重编码

`legacy/core/utils/file_utils.py` 等文件里出现 `未知歌手` 的实际字节是 `δ֪����`（GBK 文本被当作 UTF-8 再次解码后的 mojibake）。结果：

```python
if singer == "未知歌手":   # 永远不会成立
```

影响：缺歌手信息时的兜底逻辑失效，歌单匹配/展示异常。UI 里也出现「鏈煡姝屾墜」这类乱码。重写版所有字符串均以 UTF-8 正常写入，且不再依赖中文常量做分支。

### 2. CPU 上强制 fp16

`legacy/core/classify/audio_classifier.py` 的 `transcribe(..., fp16=True)` 在两处硬编码。CPU 推理时 PyTorch 报 `"LayerNormKernelImpl" not implemented for 'Half'`。重写版只在 CUDA 下启用 fp16。

### 3. 打包后配置写进临时目录

`config_loader.get_resource_path` 只认 `sys._MEIPASS`，而 `main.py` 自己又实现了一套；PyInstaller 单文件模式下 `_MEIPASS` 是临时解包目录，写配置/数据库后重启即丢。重写版统一用 `%APPDATA%\MusicTool`，并支持 `MUSICTOOL_HOME`。

### 4. “检查模型是否存在”会触发下载

`check_model_exists()` 里调用 `whisper.load_model()`，名字是检查、实际会联网下载，且在 UI 线程里卡住。重写版只扫描 `models_dir` 与 `~/.cache/whisper` 的文件列表，不加载模型。

### 5. 分类结束把引擎置空，随后又访问

`ClassifyPipeline.classify_files()` 末尾 `_cleanup_audio_resources()` 把 `self.audio_classifier = None`；紧接着 `reclassify_instrumental()` 读 `self.audio_classifier.max_windows` → `AttributeError`。重写版作业生命周期内引擎由作业持有，结束统一 `close()`。

### 6. `merge_results` 键缺失 + 依赖副作用的去重

`merged['instrumental']` 可能不存在；去重写成 `if not seen.add(x)` 这类依赖 `set.add` 返回值的技巧，可读性差且容易在重构时改变语义。重写版显式初始化、显式判断。

### 7. 长音频 Python 逐帧循环

旧版整首读入内存后按 512 hop 用 Python 循环算 RMS，几千首时非常慢；FFmpeg 管道补丁还硬编码跳过 44 字节 WAV 头。重写版用 NumPy 分帧向量化计算，FFmpeg 直接输出 f32le 裸流。

### 8. “极速模式”仍然导入 torch/whisper

`FAST` 模式构造 pipeline 时就 import 重依赖，机器没装 ML 依赖直接起不来；`classify_file` 里还 import 了未使用的 torch。重写版引擎延迟导入，`name` 模式完全不需要 ML 依赖。

### 9. 工程与 UI 的“臃肿”

- `ui/common/index.html` 283 KB，内容是与音乐无关的「3D 太阳系」演示，还引用了不存在的 `vendor/`；
- 旧 `tools/` 曾捆绑约 230 MB 第三方二进制（酷狗转换器、第二个 ffmpeg、导出器）；重写版只保留一个 `ffmpeg.exe`，酷狗相关程序已移到 `legacy/tools-kugou/`；
- 业务散落在 9 个 controller，`classify_direct.py` 35 KB，UI 与算法互相调用；
- 依赖钉死 `torch==2.2.0` 与 Python 3.12 兼容性差；
- 无测试、无类型、无 lint。

重写版：删掉无关页面与第三方二进制（`legacy/` 保留备查），后端按 config/store/library/classify/services 分层，前端按页面拆分，新增 22 个 pytest 用例。

## 二、重写过程中发现并修复的缺陷

| # | 缺陷 | 现象 | 修复 |
| --- | --- | --- | --- |
| 1 | FFmpeg 定位死锁 | 首次调用 `find_ffmpeg()` 永久卡住（faulthandler 栈停在 `find_ffmpeg line 42`） | `find_ffmpeg` 持 `Lock` 时又调 `ffmpeg_version()` 取同一把锁；改为 `RLock` |
| 2 | SQL 列名二义性 | `stats()` 抛 `ambiguous column name: language` | `GROUP BY language` 改为 `GROUP BY 1`，`by_language` 返回 dict |
| 3 | 聚合函数未定义变量 | 所有“有语种票”的分类都会 `NameError: language_windows` | 改为按主语种统计有效一致窗口，`agreement` 封顶 1.0；新增 `test_scoring` 覆盖 |
| 3.5 | 无证据被当成“纯音乐” | 未装 whisper 时，标准模式把 3 首歌全部判成 `instrumental` 且置信度 1.0；每个窗口失败后留下 `unknown/0`，聚合公式把“没有语种票 + 没有人声证据”算成了满分纯音乐 | `analyze_track` 在所有窗口都失败时抛错；`aggregate` 在“零票且未做人声校验”时把分数压到 ≤0.45，宁可 `unknown` 也不伪造纯音乐 |
| 4 | 歌单比对 0 命中 | 参考文件夹明明同曲，`match_rate` 恒 0 | `parse_filename` 返回 dict，旧调用按元组解包，拿到的是 `"artist"/"title"` 两个键名；改为按键取值 |
| 5 | 转换输出跑回源目录 | 计划显示目标在源文件夹，`keep_structure` 失效 | `Path(folder)` 是绝对路径，`root.joinpath(abs)` 会丢弃 root；改为相对库根目录计算，API 传入 `library.paths` |
| 6 | 分拣文件名双扩展名 | 生成 `森林..wav` | DB 里 `ext` 带点，又拼了一次 `.`；统一 `lstrip('.')` |
| 7 | 品质分析把 WAV 判成有损 | `rating` 显示“高”、`lossless=false` | `ext` 带点导致集合比较失败；统一去点后判断 |
| 8 | 分类返回元组错位 | 结果字段串位 | `_classify_track` 增加一个返回值后调用方未同步；统一为 9 项 |
| 9 | 每首歌重复计算签名 | 大批量分类 CPU 空转 | 签名移到循环外算一次 |
| 10 | 诊断准确率恒 100% | 人工修正后诊断永远“全对” | 诊断误用了 effective language（已被修正覆盖），改为读原始 `analysis.language` |
| 11 | 前端跨路由监听累积 | 多次切页后一次点击触发多次请求 | 每次路由重建 `#view` 容器 |
| 12 | 引擎 FFmpeg 字段形状不一致 | 已安装 ffmpeg 却显示“未找到” | 后端返回版本字符串，前端按对象读取；启动时归一化 |
| 13 | 设置保存 400 | 保存后配置未生效 | 设置页把 patch 包在 `{settings}` 里，API 期望直接 patch；改为直接提交 |
| 14 | 设置页导航像浏览器默认按钮 | 灰底、宽度不足 | `.nav-item` 补 `border/background/width/text-align` |
| 15 | 审核页筛选条不显示 | 无法切换低置信度/未分析/已修正 | `head()` 漏拼 `toolbar()` |
| 16 | 审核抽屉修正无效 | 抽屉在 `#view` 外，页面监听收不到 | 给 `#drawer` 单独挂委托并清理 |
| 17 | 转换计划重复挂载 | 多次生成计划后监听叠加 | 只重绘 `#cv-plan-host` |
| 18 | 报告柱状条错位 | 丢失语种标签、列数对不上 | 重写 `bars()` 模板与 `.lang-bar .name` 样式 |
| 19 | 单窗解码陷入 hallucination 循环 | 真实曲库测试时一首 2 分钟的歌卡住 10 分钟以上，GPU 持续占用 | 歌曲/噪声上 Whisper beam search 会生成超长重复文本；`transcribe` 改为 `beam_size=1, best_of=1`，收紧 `no_speech/logprob/compression_ratio`，温度只回退到 0.2 |
| 20 | `（原声带BGM）` 不识别为纯音乐 | 关键词只匹配 `(BGM)`/`[BGM]`，且 `\b` 在汉字与字母之间不成立 | 增加裸 `bgm` 子串检测；文件名规则修复后纯音乐文件名命中 7 → 8 首 |
| 21 | 网页端滚动/操作明显卡顿 | 同一份界面在桌面窗口尚可，在浏览器里滚动掉帧；每张卡片、标题栏、遮罩都有 `backdrop-filter`，三个 52vw 光斑持续动画 | 去掉全部 `backdrop-filter`，光斑改为静态、缩小模糊半径；只在合成层做一次性绘制；轮询改为自适应且仅在进度变化时重绘 |
| 22 | 浅色主题下开关/图表状态不可见 | 主题覆盖规则特异性过高，把 `:checked` 渐变和 CSS 变量拼出的图表色覆盖掉 | 补充浅色主题的 `:checked` 规则；柱状图颜色改用十六进制值（`var(--x)88` 不是合法颜色） |
| 23 | `pytest` 误收旧项目测试 | 收集到 `legacy/tests` 导致大量无关失败 | 新增 `pytest.ini` 固定 `testpaths=tests` |
| 24 | 页面请求打到静态服务器 | 点选择/扫描时弹 `501 Unsupported method ('POST')` 的 HTML | 旧实例/端口错位时页面与 API 不同源；index.html 注入实际端口 `window.__MUSICTOOL_BASE__`，API 只用该基址；遇到 HTML 501 给出中文诊断 |
| 25 | 无法从网页/浏览器彻底退出 | 关标签页后本地服务还在，端口一直被占用 | 新增 `POST /api/app/quit` 与侧栏「退出应用」；桌面同时关闭窗口，浏览器显示“已退出” |
| 26 | 格式转换只能转音乐库 | 想转一个还没入库的文件夹做不到 | `convert.collect_folder` 直接读任意文件夹，`plan/start` 增加 `folder`；前端增加「自选文件夹」来源 |
| 27 | 外部工具无法停止、控制台刷 502 | kugou-exporter 登录失败日志不断输出，用户以为程序报错 | 记录 Popen，新增 `stop_tool` 与「停止」按钮；Web 工具改为无窗口后台运行，日志写入 `logs/kugou-exporter.log` |
| 28 | 标签页编码错误导致乱码 | 真实 MP3 的 ID3 标签被错误解码，歌单里显示 `����` | `read_metadata` 检测 U+FFFD/连续 Latin-1 乱码，坏标签置空并回退到文件名解析 |
| 29 | 歌单模板含义不清 | 用户不知道「文件名模板」是列表文字还是磁盘文件名 | 歌单页改「歌单行格式」并注明只影响文字；分拣页改「文件重命名模板」并注明会写入磁盘 |
| 30 | 歌单比对只能对音乐库 | 用户想比较两份外部歌单 | 新增「双歌单互比」与 `/api/compare/lists`，支持文件夹/txt/m3u，且兼容「歌手-歌名」顺序相反 |
| 31 | 浏览器模式无法选本地文件夹 | 点「添加目录」提示“目录选择仅在桌面窗口可用” | `--web` 没有 pywebview 窗口，后端改用 PowerShell+WinForms 弹 Windows 原生对话框；失败时前端可手动粘贴路径 |
| 32 | 双实例导致 501 与端口错位 | 同时存在两个 `main.py`，窗口和 API 不是同一进程，页面把 POST 发到旧静态服务 | 增加 `instance.lock` 单实例锁与端口探测；重复启动提示关闭旧窗口；API 错误显示页面来源和请求地址 |
| 33 | `localhost` 访问时所有 POST 变 501 | 页面从 `http://localhost:8731` 打开，注入的 API 基址却是 `http://127.0.0.1:8731`；JSON POST 触发跨域 OPTIONS 预检，服务端未实现 `do_OPTIONS`，`BaseHTTPRequestHandler` 返回 HTML 501。前端诊断变量名又误写成 `API_BASE`，把真实错误掩盖成 `API_BASE is not defined` | 新增 `do_OPTIONS`（204 + CORS）与 `Access-Control-Allow-*`；index.html 按请求 `Host` 注入页面同源基址；前端诊断改用 `base` 并显示页面来源/请求地址 |
| 34 | 选择目录后添加目录偶发 501 | 点击「添加目录」先 POST `/api/library/pick`，该路由不读请求体（`{}` 两个字节）；HTTP/1.1 keep-alive 复用连接时，残留的 `{}` 与下一个请求行拼成 `{}POST /api/library/folders`，`BaseHTTPRequestHandler` 解析出非法方法并返回 HTML 501 `Unsupported method`。表现为“对话框选完就报错”，手动粘贴路径有时正常 | `_dispatch` 入口统一 `_drain()`，把请求体恰好读一次并缓存；**API 响应统一 `Connection: close`**，从根上避免残留/分块体污染下一个请求；桌面模式目录选择与增删改走 pywebview bridge，不再经过 HTTP。新增 `tests/test_server_keepalive.py` 验证响应关闭连接、新连接请求正常 |
| 35 | 设置页一次弹三个目录框、取消后继续弹 | `settings.js` 的 `mount()` 用 `host.addEventListener('click')`，每次 `rerender()` 都再叠加一个监听器；一次点击触发多次 `chooseFolder()` | 改为 `host.onclick = ...` 覆盖旧监听；后端 `Api` 增加 `_dialog_lock`，重复调用 `pick_folder/pick_file` 返回 `busy`，从两侧保证一次只开一个对话框 |
| 36 | 模型只能选不能下载 | 模型下拉固定 5 项，未缓存时静默失败；用户不知道要下载 | 新增 `model_catalog`（大小/已缓存状态）与 `/api/models/download` 后台任务；设置页显示缓存状态、未下载时给“下载此模型”，保存或开始分类时也可触发 |
| 37 | 音乐库不知道当前目录、清空/全选缺失 | 页面只列曲目，不显示库目录；全选只勾当前 60 首；没有清空入口 | 页头显示目录 chips；新增「全选筛选结果」（`/api/tracks/ids`，跨页 12 万上限）与「清空库」（只删索引，不删文件，二次确认）；批量按钮补 tooltip 与说明 |
| 38 | 分类进度被历史覆盖、取消无反馈 | 进度条在页面底部不可见；点历史任务会替换当前进度；取消后没有明确完成提示 | 进度卡移到页面顶部并置顶；历史改为 modal 只读查看；取消前二次确认，POST 后轮询到任务真正 `cancelled/done/error` 再提示；右侧新增“本次执行”摘要（模式/模型/范围/输出目录警告） |
| 39 | 输出目录只能手输 | 设置页输出根目录只有文本框 | 增加「选择」按钮，复用 `chooseFolder()`；设置页保存后立即生效 |
| 40 | 扫描完成 0 首、分类显示 0 首 | `_sanitize` 把扩展名统一存成不带点的 `mp3`，而 `iter_audio_files` 用带点的 `.mp3` 比较，导致目录有 1248 首却一首都不入库；分类自然显示“待处理 0 首” | 扫描端统一补点后再比较（`{"." + e.lstrip(".")}`），同时新增 `tests/test_library.py` 覆盖带点/不带点两种设置；添加目录后自动触发扫描 |
| 41 | 分类历史无法清理 | 跑过多次分类后历史越积越多，只能等 `JobManager` 自动裁剪 | 新增 `JobManager.clear_history()` 与 `POST /api/jobs/clear`，只删除已完成/取消/失败的任务，运行中的任务和进度保留；分类页历史卡增加「清空历史」二次确认 |
| 42 | 转换页 tab 图标与文字不在一行、按钮像被裁切 | `.seg button` 没有 flex 对齐且宽度偏窄；`.card` 的 `overflow:hidden` 把按钮外阴影裁掉 | `.seg button` 改为 inline-flex、居中、`gap:7px`、`white-space:nowrap`、高度 32px；转换设置卡改 `overflow:visible`，按钮阴影/圆角完整显示 |
| 43 | 人工修正随音乐库清空一起丢失 | `corrections` 外键关联 `tracks`，`clear_library()` 会级联删除；同一首歌重新入库后又要重新审核 | 新增独立 `manual_library` 表（歌名+歌手 NFKC 精确匹配、语言/纯音乐/备注），不随 tracks 清空；审核修正自动写入；新增「人工分类库」页，支持新增/编辑/删除/搜索/应用到音乐库/清空二次确认；分类流水线在文件名规则之前先查人工库，命中直接采用（来源 `manual-library`），不再重复分析 |
| 44 | 歌单预览只显示 300 首 | 前端预览 payload 写死 `limit: 300`，后端还默认 200、上限 500 | 前端移除 limit；`playlist_preview` 未传 limit 时不截断，传了才截断；2000 首也完整预览与导出 |

| 45 | 桌面窗口不能拖动缩放/最大化；按钮不够胶囊；批量按钮区分不清 | `frameless=True` 让 WinForms 使用无边框窗体，失去系统缩放边缘；`.btn` 半径只有 11px；三个批量按钮同色 | `main.py` 在窗口创建后用 `WS_THICKFRAME + WS_MAXIMIZEBOX` 恢复原生缩放/最大化，最小尺寸 1180×720（常规比例，五个模式一行）；`resizable=True`；`.btn/.btn-sm/.ghost-btn` 圆角改 999px；批量按钮改为青/薄荷/琥珀三种胶囊；「分类选中」改为跳转分类页并聚焦参数卡、带入已选范围 |
## 三、验证

- `python -m compileall -q app main.py` 通过；
- `node --check` 全部前端模块通过；
- `pytest -q`：**53 passed**（规则/聚合/比对/存储/分拣/歌单生成与提取/任意文件夹转换/工具箱/原生目录对话框/HTTP keep-alive/模型目录/扩展名扫描/人工分类库（含应用到库写入逐曲修正）/任务历史）；
- 新增人工库端到端：修正自动入库 → 应用匹配 1 首 → 清空音乐库后人工记录仍在 → 重新扫描 + 分类直接命中 `manual-library`（不加载模型）→ 清空人工库/历史成功；
- 隔离环境（`MUSICTOOL_HOME=docs/.test-home`）端到端：扫描 3 首 → 文件名分类 → 人工修正 → 歌单比对 100% → 品质分析（WAV 无损）→ 分拣计划 → MP3 转换 → 报告导出，全部成功；
- 新增端到端：任意文件夹 2 首 → 带序号歌单 TXT（`1. 周杰伦 - 晴天`）→ 转 MP3 成功 → 双歌单互比（反向顺序可匹配）；
- 浏览器同源验证：`http://localhost:8731` 访问时注入基址为 `http://localhost:8731`，OPTIONS 预检返回 204，带 Origin 的 POST 返回 200 且带 `Access-Control-Allow-Origin`；退出后 8731 端口释放；- 八页 UI 用 Edge headless 截图逐页检查（见 `docs/shot-*.png`）。

### v3.5 窄窗口与启动位置

- **#45 启动窗口偏移**：无边框窗口会继承上次系统位置；`main.py` 每次启动读取工作区并调用 `SetWindowPos` 居中，同时只匹配**本进程**的窗口，避免多实例时把别人的窗口挪走。
- **#46 窄窗口卡片/表格被裁切**：音乐库表格在 ≤1360px 隐藏品质/来源/状态列，≤860px 再隐藏时长；表格容器改为可横向滚动；分类模式卡在 ≤1180px 改 3 列、≤860px 改 2 列，避免 4+1 的孤卡。
- **#47 设置页左栏占宽**：设置改为顶部横向 tab（可横向滚动），保存/恢复按钮放在 tab 下方右侧，内容区全宽，不再在窄窗口把左侧导航挤成整行。
- **#48 跳转自动滚动**：去掉 `scrollIntoView({block:'center'})`，并把 `.main` 的 `scroll-behavior` 改为 `auto`；从音乐库点“分类选中”后停在页面顶部，模式选择不会被滚出视口，只高亮参数卡。
- **#49 全量分类窗口策略**：标准/严格/深度分别使用独立窗口数（默认 4 / 6 / 10，设置页可改），三者都做逐窗语言分布并开启转录校验；不再全局强制 4 窗口，也不再让标准模式跳过转录。分类页按模式估算耗时（1248 首标准约 5 小时）。GPU 仍为 CUDA + fp16。


## 四、仍需注意

- 未安装 ML 依赖时，标准/严格/深度模式会按曲记录“引擎不可用”错误（作业不会崩），不再把无法分析的曲目误判为纯音乐；界面会提示安装命令。
- 纯音乐判定是概率问题，不存在 100%；建议保留人工审核环节。
- 旧酷狗加密格式（KGG 等）不再内置转换器，需外部工具先解密为普通音频。






## 50. 窗口尺寸不记忆、模型未下载无下载引导

- 关闭/缩放时把窗口外框尺寸写入 `ui.window_width/height`，下次启动按当前 DPI 还原并居中，避免每次回到固定尺寸。
- 分类页模型未缓存时，执行设置下方显示“未缓存 + 立即下载”，点开始分类也会先弹下载确认，不再要求先去设置页。
- 验证：`pytest` 53 passed；窗口尺寸实测保存 1260×780 并在重启后恢复。

### v3.7 模型下载进度与退出保护

- **#51 模型下载只有 0% 到 100%**：后端改为流式下载，支持断点续传、每 1MB 回调进度，显示 `已下载 / 总量 · 速度 · 剩余`；分类页把进度合并到“执行设置”的左下状态行，不再额外占一块卡片。
- **#52 半截模型被当成已缓存**：旧下载中断可能留下 140MB 的 `medium.pt`，而 `is_downloaded` 只检查 >1MB；现按目录标注大小校验（≥80% 才算完整），并把残留 `.pt` 改为 `.part` 续传。
- **#53 下载中退出/开始分类无提示**：关闭窗口时若模型下载中，弹窗选择“继续下载”或“退出并清理未完成文件”；退出会取消任务并删除 `.part`；下载中开始分类会提示等待完成。
- **#54 下载只能取消不能暂停**：暂停/继续按钮写入 Job 的 pause 事件；下载循环在每 1MB 前检查，暂停时保留 `.part` 不读网络，继续后从断点后续传；取消会二次确认并删除 `.part`。
- 验证：`pytest` 53 passed；tiny/base 实测流式下载进度、取消清理；窗口尺寸保存/恢复。



### v3.8 分类暂停与操作锁定
- **#55 分类任务只能取消不能暂停**：Job 增加 pause 事件；worker 在每首开始前检查，当前曲目完成后停下并关闭模型释放显存，继续时重新加载；UI 增加暂停/继续按钮和“已暂停”状态。
- **#56 分类中修改音乐库/设置可能破坏任务**：新增 `ensureClassifyIdle()`，保存设置、恢复默认、添加目录、清空音乐库、重新扫描都会提示先取消分类任务。
- 验证：两首测试音频暂停后 done=1/2，继续后 2/2 完成。
