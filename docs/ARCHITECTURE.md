# 架构说明（MusicTool 3.0）

## 总体

```
┌─────────────────────────────────────────────────────────┐
│ pywebview (WebView2)  ← main.py 创建无边框窗口          │
│   web/index.html + styles.css + js/views/*.js           │
└───────────────▲─────────────────────────────────────────┘
                │ HTTP / JSON（127.0.0.1:随机端口）
┌───────────────┴─────────────────────────────────────────┐
│ app/server.py  ThreadingHTTPServer（仅本机回环）        │
│   GET 静态文件（web/，防目录穿越）                      │
│   /api/*  → app/api.py                                  │
└───────────────▲─────────────────────────────────────────┘
                │ 方法调用
┌───────────────┴─────────────────────────────────────────┐
│ app/api.py  业务动作（bootstrap/settings/library/…）     │
│   ├─ classify.ClassifyPipeline → JobManager             │
│   ├─ services.compare / organize / convert / diagnose   │
│   ├─ services.playlist（歌单生成/导出/按歌单提取）      │
│   ├─ services.toolbox（Kugo / exporter / GoMusic 启动器）│
│   └─ classify.engine.AudioEngine（Whisper 懒加载）       │
│ app/store.py SQLite（WAL，线程本地连接）                 │
└─────────────────────────────────────────────────────────┘
```

为什么用「本地 HTTP + WebView」而不是直接 pywebview JS API：

- 一套业务接口同时服务桌面窗口和浏览器（`--web`），调试与截图都方便；
- 前端可用标准 `fetch`、ES Modules、CSS 动画，不需要 Node 构建链；
- 后端仍是纯 stdlib，依赖只有 pywebview/pyyaml/mutagen/numpy。

## 线程模型

- HTTP 由 `ThreadingHTTPServer` 处理，每个请求短平快，不做重活。
- 扫描/分类/复制/转换全部是 `JobManager` 后台线程，HTTP 立即返回 job id。
- 前端自适应轮询 `/api/jobs`：任务运行时约 1.2 s，空闲 4–5 s；页面隐藏时暂停；进度未变化不重绘。
- `JobManager` 对分类作业加独占锁（`exclusive=True`），避免两个分类同时抢 GPU；扫描/转换可并行。
- SQLite 每个线程一条连接；写操作走 `RLock`，WAL 允许并发读。
- Whisper 模型只在分类线程内加载/使用，`engine.close()` 在作业结束时释放显存。

## 数据模型

`tracks`：路径为主键来源（`sha1(normcase(path))[:16]`），保存元数据、大小、mtime、封面标记、`missing`。
`analyses`：每次自动分析的完整结果（语种、置信度、纯音乐分、来源、理由、窗口、引擎、模型、耗时、签名）。
`corrections`：人工修正（永久覆盖）。
`meta`：最近扫描、最近分析、库摘要等 JSON。

`manual_library`：独立的人工判定库（`id` 由规范化歌名+歌手哈希，语言/纯音乐/备注/时间），不建外键，清空 tracks 不会删除；分类前按同一哈希精确命中。

读取列表时通过 `_EFFECTIVE` 视图合并：有人工修正 → `source='manual'`、`confidence=1.0`、纯音乐标记与语种同步；否则用最新分析。这样「审核」与「统计」看到的是最终结果，而诊断能读到原始分析。

`classify_signature` 把模式、窗口、阈值、语种表、白名单、模型拼成 sha1 前 16 位；重新分类时同签名结果可跳过，改参数即自动失效。

## 接口分层

- `/api/bootstrap` 一次返回应用信息、配置、统计、引擎状态、语言/模式/预设/格式等元数据，前端只在启动与任务完成后刷新。
- 列表：`/api/tracks`（query/language/sort/offset/limit/include_missing）。
- 单曲：`/api/tracks/<id>`（含封面 URL）、`/api/cover/<id>`。
- 作业：`/api/library/scan`、`/api/classify`、`/api/organize/execute`、`/api/convert/execute` 返回 Job；`/api/jobs`、`/api/jobs/<id>`、`/api/jobs/<id>/cancel` 轮询/取消，`POST /api/jobs/clear` 清理已结束的历史。
- 人工分类库：`GET|POST /api/manual-library`、`DELETE /api/manual-library/<id>`、`POST /api/manual-library/apply`、`POST /api/manual-library/clear`；独立于 tracks 的 `manual_library` 表，分类前精确匹配。
- 计算型：`/api/compare`、`/api/diagnose`、`/api/report/*`、`/api/quality`、`/api/classify/preview`。
- 歌单：`/api/playlist/preview`（文件夹→模板化条目）、`/api/playlist/export`（txt/csv/xlsx/docx/markdown）、`/api/playlist/copy`（按匹配结果复制/移动文件，返回 Job）。
- 工具箱：`GET /api/tools`（检测本地 Kugo/exporter、加密扩展名、酷狗 DB）、`POST /api/tools/launch`（GUI/本地 Web/外链）、`POST /api/tools/scan`（盘点目录内加密文件）。
- 配置：`GET|POST /api/settings`、`POST /api/settings/reset`；写入前 `_sanitize` 夹取范围。

## 前端

- `js/app.js`：hash 路由、导航、引擎状态、job 轮询、全局事件委托、启动扫描。
- `js/store.js`：极小的全局状态 + `EventTarget` 事件总线。
- `js/util.js`：DOM/格式化/API/toast/modal/抽屉/文件夹选择等公共件。
- `js/views/*.js`：每页导出 `render(params)` 与 `mount(host, params)`；`mount` 可返回 cleanup，路由切换时执行。
- 主题：`data-theme="dark|light"` 挂在 `<html>`，首选色存 `localStorage.musictool.theme`；`index.html` 内联脚本在首帧前应用，避免闪烁。
- 每次导航重建 `#view` 容器，避免页面级监听跨路由累积。
- 样式全在 `web/styles.css`：CSS 变量 + 玻璃卡片 + 极光背景 + 语义色（中/日/韩/英/其他/纯音乐）。

## 打包注意

如使用 PyInstaller：需把 `web/`、`tools/ffmpeg.exe` 作为数据文件带上；配置/数据库/模型都已固定在 `%APPDATA%\MusicTool`，不会写入临时目录。`main.py` 在窗口创建失败时会自动回退到系统浏览器。
