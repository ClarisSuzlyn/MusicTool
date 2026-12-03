# 打包与分发方案

## 先说结论

| 方案 | 安装后体积 | 压缩包/安装器 | 适合谁 | 建议 |
|---|---:|---:|---|---|
| Lite（仅文件名 + FFmpeg） | 实测 169 MB | zip 66.8 MB / 安装器 49.8 MB | 大多数人 | ✅ 首选 |
| Lite 无 FFmpeg | 约 40–55 MB | 约 20–30 MB | 只做文件名分类 | ❌ 转码/音频分析会缺功能 |
| 完整 CPU（含 Whisper） | 约 2.0–2.5 GB | 约 1.1–1.5 GB | 离线、无 GPU | ⚠️ 单独发“增强包” |
| 完整 CUDA（含 cu124 torch） | 约 4.5–6 GB | 约 3–4 GB | 有 NVIDIA、完全离线 | ❌ 不建议塞进主安装包 |

> 体积按 Windows x64、Python 3.12、PyInstaller `onedir` 估算，实际随依赖版本浮动。

> **Lite 包不含 torch / openai-whisper / 模型**：文件名速判、扫描、歌单、转码可用；音频语种识别需要后续的 ML 增强包，或在有 Python 的环境按 `requirements-ml.txt` 安装。

## 为什么本机是 4–5 GB

- `.venv` 里的 CUDA 版 PyTorch 占大头（安装后 2–4 GB）；
- CUDA 运行库、cuDNN、torchaudio 等；
- Whisper 模型 `small.pt` 约 466 MB；
- FFmpeg 约 101 MB；
- 旧项目 `legacy/` 约 133 MB。

这些**都不应该打进主安装包**。打包时用干净的构建环境，只带程序真正需要的文件。

## 推荐：Lite 便携版 + 可选增强

### Lite 包包含

- Python 运行时（PyInstaller 自带）；
- `app/`、`web/`、`main.py`；
- `pywebview`、`PyYAML`、`mutagen`、`numpy`；
- `tools/ffmpeg.exe`；
- 启动脚本 / 图标。

不含：torch、Whisper、模型、酷狗工具、`legacy/`、测试、`.venv`。

首次启动时：

1. 文件名速判、扫描、歌单、分拣、转码、报告都可用；
2. 需要音频语种识别时，提示安装“音频增强包”；
3. 增强包按显卡自动选择 CPU 或 CUDA 版 torch，并下载 `small.pt`；
4. 下载走应用内的模型下载器，支持暂停/继续/断点续传。

这样主安装包可以控制在 **80 MB 以内**，用户不需要为了偶尔用一次分类就下载几个 GB。

### 增强包两种做法

- **在线安装（推荐）**：安装器/设置页调用 `scripts/setup-ml.ps1`，从镜像安装 torch + whisper，再下载模型；不占 GitHub Release 配额。
- **离线增强包**：单独发布 `MusicTool-3.0-ml-cpu.zip`（约 1.2 GB）或 `ml-cuda.zip`（约 3 GB），用户按需下载。

> GitHub Release 单个文件上限 2 GB；CUDA 包通常需要拆分或改用网盘/对象存储。

## 安装器 vs 压缩包

| | 安装器（Inno Setup） | 便携 zip |
|---|---|---|
| 用户体验 | 开始菜单、卸载、关联文件 | 解压即用 |
| 体积 | 略大（安装器本身几 MB） | 略小 |
| 权限 | 可按用户安装，无需管理员 | 无需安装 |
| 风险 | PyInstaller 易被误报；卸载要清理 `%APPDATA%` | 透明、易排查 |
| 推荐 | 面向普通用户 | 面向折腾/绿色版 |

建议：

1. 主发 **Lite 便携 zip**；
2. 如果用户反馈“不会解压/找不到启动项”，再做 **Inno Setup 安装器**；
3. 两者都从同一份 `dist/MusicTool/` 目录打包，避免两套构建。

## PyInstaller 注意点

- 用 `onedir`，不要 `onefile`：onefile 每次启动解压几百 MB，慢且更容易被杀软拦截；
- 把 `web/` 作为数据目录带上：
  ```powershell
  pyinstaller --noconfirm --clean --windowed --name MusicTool ^
    --add-data "web;web" ^
    --add-data "tools/ffmpeg.exe;tools" ^
    main.py
  ```
- `pywebview` 需要隐藏导入，必要时加 `--hidden-import=webview.platforms.edgechromium`；
- 不要打包 `.venv`、`legacy`、`tests`、`docs` 里的截图/测试数据；
- 在干净虚拟环境构建，避免把开发依赖带进去；
- 构建前确认 `app/config.py` 的 `APP_VERSION` 与安装包版本一致。

## 体积控制清单

- [ ] 构建环境没有 CUDA torch（Lite 包）
- [ ] 没有 `legacy/`、`tests/`、`.pytest_cache/`、`__pycache__/`
- [ ] 没有 `*.pt`、`*.db`、`*.log`、测试音频
- [ ] `tools/` 只放 `ffmpeg.exe`，不放酷狗转换器
- [ ] 压缩包内没有 `%APPDATA%` 数据
- [ ] Release 资产 < 2 GB/文件；大文件拆分或走外部存储

## 运行数据放哪

安装包与源码都**不包含**用户数据。配置、数据库、模型、日志、导出文件都在：

```
%APPDATA%\MusicTool\
```

卸载时是否删除由安装器询问；便携版删除目录即可，用户数据可保留。
