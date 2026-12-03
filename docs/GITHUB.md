# 把 MusicTool 传到 GitHub

仓库地址：<https://github.com/ClarisSuzlyn/MusicTool>

## 仓库里有什么

| 内容 | 是否入库 | 说明 |
|---|---|---|
| `app/`、`web/`、`tests/`、`docs/` | ✅ | 源码、测试、文档、少量截图 |
| `.venv/` | ❌ | 本机虚拟环境，含 CUDA PyTorch，通常 4–5 GB |
| `tools/` | ❌ | FFmpeg、Kugo/exporter 二进制；按文档自行下载 |
| `legacy/` | ❌ | 旧版代码本地归档，不参与运行 |
| `%APPDATA%\MusicTool\` | ❌ | 配置、数据库、模型、日志、导出文件 |
| `*.pt`、`*.db`、`*.log`、测试音频 | ❌ | `.gitignore` 已排除 |

所以 GitHub 仓库只有约 **4 MB**，本机的 5 GB 不是源码。不要把 `.venv`、`tools`、`legacy` 强行提交；GitHub 单文件 100 MB 限制和 LFS 配额都会让仓库更难用。

## 本次发布方式

本次重构使用**全新历史**覆盖 `main`（此前旧项目历史不再保留），以适应“直接全部改写、不需要备份”的要求：

```powershell
cd P:\DSAI-Workspace\MusicTool-publish2
git init -b main
git add -A
git commit -m "重构：MusicTool 3.0（Web UI、分类引擎、歌单/工具箱）"
git remote add origin git@github.com:ClarisSuzlyn/MusicTool.git
git push --force origin main
```

HTTPS 在当前网络会连接重置，使用 SSH 远程：`git@github.com:ClarisSuzlyn/MusicTool.git`。

## 日常更新

```powershell
cd P:\DSAI-Workspace\MusicTool-publish2
git add -A
git commit -m "描述这次改动"
git push origin main
```

不要在主工作区直接 `git add .`：那里有 `.venv`、`tools`、`legacy` 和测试数据，容易误传。

## 别人克隆后怎么跑

```powershell
git clone https://github.com/ClarisSuzlyn/MusicTool.git
cd MusicTool
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

此时只有文件名速判可用。需要音频语种识别时：

```powershell
# 有 NVIDIA 显卡：先装 CUDA 版 torch，再装 whisper
.\.venv\Scripts\python.exe -m pip install torch==2.6.0 torchaudio==2.6.0 --index-url https://download.pytorch.org/whl/cu124
.\.venv\Scripts\python.exe -m pip install -r requirements-ml.txt
```

国内网络卡在 0% 时可用阿里云镜像：`https://mirrors.aliyun.com/pytorch-wheels/cu124/`。

FFmpeg 不入库，二选一：

1. 放到 `tools/ffmpeg.exe`（与仓库同级的 `tools` 目录，已被忽略）；
2. 安装到系统 PATH，程序会自动发现。

模型首次使用会自动下载到 `%APPDATA%\MusicTool\models\`；也可提前把 `small.pt` 放进去。

## 不要用 Git LFS 存这些

LFS 有配额，也给克隆者增加负担。第三方 exe、模型、测试音乐都不属于源码。真要分发完整包，用 GitHub Releases 上传 zip；仓库只放源码。

## 上传前检查

- [ ] `git status` 没有 `.venv/`、`tools/`、`legacy/`、`docs/.*`
- [ ] 没有 `config.yaml`、`*.db`、`*.log`、`*.pt`
- [ ] `pytest -q` 通过（53 个用例）
- [ ] README 截图链接可打开（`docs/shot-*.png` 已入库）
- [ ] 版本号同步 `app/config.py` 的 `APP_VERSION`
- [ ] 第三方项目与许可证已记录在 `docs/CREDITS.md`

## 关于 `@项目名`

GitHub 的 `@用户名` 只是提及某个人/组织，**不会自动拉取代码、release 或安装依赖**。复用第三方项目的正确方式：

1. 文档给出仓库链接与许可证；
2. 包管理器声明依赖（`pip` / `npm`）；
3. 需要二进制时链接官方 Releases，由用户自行下载；
4. 源码级复用时用 git submodule 或 fork，并遵守许可证。

本项目的上游工具、许可证和致谢见 [`CREDITS.md`](CREDITS.md)。
