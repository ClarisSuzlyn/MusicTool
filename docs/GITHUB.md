# 把 MusicTool 传到 GitHub

## 先弄清 5 GB 是怎么来的

| 目录 | 大小 | 是否入库 | 说明 |
| --- | ---: | --- | --- |
| `.venv/` | 4.7 GB | ❌ | 本机虚拟环境，含 CUDA 版 PyTorch（约 2.5 GB 安装后更大） |
| `tools/` | 172 MB | ❌ | `ffmpeg.exe`（101 MB）+ 两个酷狗工具（79 MB） |
| `legacy/` | 133 MB | ❌ | 旧版项目存档，仅本机留档 |
| `docs/ui-audio/`、截图 | 72 MB | 音频❌ / 截图✅ | 截图约 5 MB，可入库 |
| `app/ web/ tests/ docs/*.md` | **约 1 MB** | ✅ | 真正的源码 |

所以仓库本身只有约 1 MB；5 GB 全是本机环境、第三方二进制和旧项目。`.gitignore` 已经把这些排除，
直接 `git add .` 不会把它们带进提交。

## 最省事的做法（推荐）

```powershell
cd P:\DSAI-Workspace\MusicTool
git init
git add .
git status          # 确认列表里没有 .venv / tools / legacy
git commit -m "MusicTool 3.0: local music language organizer"
git branch -M main
git remote add origin https://github.com/<你的账号>/<仓库名>.git
git push -u origin main
```

如果 `git status` 里仍出现大文件，说明 `.gitignore` 没生效或文件在加入 `.gitignore` 之前已被
`git add` 过：

```powershell
git rm -r --cached .venv tools legacy docs/ui-audio
git add .
git commit -m "drop local binaries"
```

## 别人克隆后怎么跑

```powershell
git clone <仓库地址>
cd MusicTool
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

此时只有文件名速判可用，这是正常的：语音识别依赖体积大，按需安装：

```powershell
# 有 NVIDIA 显卡：先装 CUDA 版 torch，再装 whisper
.\.venv\Scripts\python.exe -m pip install torch==2.6.0 torchaudio==2.6.0 --index-url https://download.pytorch.org/whl/cu124
.\.venv\Scripts\python.exe -m pip install -r requirements-ml.txt
```

> 国内网络如果卡在 0%，可改用阿里云镜像：
> `https://mirrors.aliyun.com/pytorch-wheels/cu124/`（见 `docs/UPSTREAMS.md` 同款思路）。

FFmpeg 不入库，二选一：

1. 把 `ffmpeg.exe` 放到 `tools/ffmpeg.exe`（与仓库同级的 `tools` 目录，已被 `.gitignore` 忽略）；
2. 或安装到系统 PATH，程序会自动发现。

Whisper 模型首次使用会自动下载到 `%APPDATA%\MusicTool\models\`；也可以提前放
`small.pt` 到该目录，避免第一次分析等待。

## 不要用 Git LFS 存这些

LFS 有配额，且给克隆者增加负担。第三方 exe、模型、测试音乐都不属于源码。真要分发完整包，
用 GitHub Releases 上传 zip（例如 `MusicTool-3.0-win64.zip`），仓库里只放源码。

## 上传前的检查清单

- [ ] `git status` 没有 `.venv/`、`tools/`、`legacy/`、`docs/ui-audio/`
- [ ] 没有 `config.yaml`（配置在 `%APPDATA%\MusicTool`，仓库里不应有个人路径）
- [ ] 没有 `music.db`、`*.log`、`docs/.*`
- [ ] `pytest -q` 通过（33 个用例）
- [ ] README 的截图链接能打开（`docs/shot-*.png` 需入库）
- [ ] 如果改了版本号，同步 `app/config.py` 的 `APP_VERSION`

## 可选：一条命令查看将提交什么

```powershell
git add -A --dry-run
```

输出里只应看到 `app/`、`web/`、`tests/`、`docs/*.md`、`docs/shot-*.png`、根目录的
`main.py`、`README.md`、`requirements*.txt`、`pytest.ini`、`启动.bat`、`.gitignore`。
