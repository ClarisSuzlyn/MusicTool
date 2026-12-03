# 上游开源项目与集成说明

旧版 MusicTool 的「酷狗解密 / 歌单导出 / 歌单迁移」能力来自三个外部项目。2026-11-30 重新核对上游后，新版把三者统一放进「解码工具箱」，**不复制源码**，而是检测版本、启动程序、盘点加密文件。

## 版本核对（2026-11-30）

| 项目 | 最新版本 | 发布形态 | 许可证 | 结论 |
| --- | --- | --- | --- | --- |
| [Kugo-Music-Converter](https://github.com/skxxxkx666/Kugo-Music-Converter) | v0.6.1（2026-08-24） | Wails 单 EXE | GPL-3.0 | 直接下载便携版作为启动器 |
| [kugou-exporter](https://github.com/Steven-Qiang/kugou-exporter) | v2.0.0（2026-08-23） | 仅源码（Node 24 + pnpm） | MIT | 保留最后一个官方二进制 v1.1.1；v2 需自行构建 |
| [GoMusic](https://github.com/Bistutu/GoMusic) | 无 release | Go 自托管 Web | MIT | 打开官方在线版 |

### Kugo-Music-Converter v0.6.1

- 旧版捆绑的是 v0.4.0（浏览器 + 本地 HTTP）；v0.5 起改为 Wails 桌面程序，v0.6.1 支持：
  - 酷狗：`.kgg`、`.kgm`、`.kgma`、`.vpr`
  - 网易云：`.ncm`
  - 酷我：`.kwm`
  - QQ 音乐：`.mflac`、`.mgg`、`.qmc*`
  - 输出：MP3 / FLAC / WAV / 原样复制
- KGG/KGM/KGMA 能否解密取决于酷狗客户端版本、登录账号与当前 VIP 权限；`%APPDATA%\KuGou8\KGMusicV3.db` 是必要条件但**不代表权限仍有效**。VIP 过期、换账号或客户端升级都可能导致解密失败，本项目不绕过权限。新版 MFLAC/MGG 需要登录 QQ 音乐客户端联网取 ekey。
- 解密核心是 Go 依赖 `unlock-music.dev/cli v0.2.12`；unlock-music 的 GitHub 仓库已被 DMCA 封禁，Python 重写不现实。
- 便携版：`Kugo-Music-Converter-v0.6.1-windows-amd64.exe`，48,712,192 字节
  - SHA-256：`0074f68e56786f2cc6097d41712917217f45d55ce3d722e81cd8b1e6028c29fc`
  - 放置位置：`tools/kugo-converter/`

### kugou-exporter

- v2.0.0 重构为多用户 + 多酷狗账号的 Node 应用，要求 Node 24、pnpm 10.29.3；**该 release 没有任何二进制资产**。
- 最后一个官方 Windows 二进制是 v1.1.1（30,201,294 字节），启动后监听 `http://127.0.0.1:3000`，导出 XiaoMusic / JSON / CSV。
- 新版保留 v1.1.1 作为开箱即用启动器，并在页面上明确标注「上游 v2 仅源码」。
- 放置位置：`tools/kugou-exporter/`

### GoMusic

- Go 自托管 Web 应用，没有 Windows 发布包；官方在线版：<https://music.unmeta.cn>
- 用途是把网易云 / QQ / 酷狗 / 酷我 / 咪咕 / 汽水 / Apple Music / Spotify 的公开歌单导出为文本，再交给 TuneMyMusic 等迁移。
- 新版以外部链接方式集成，不引入 Go 运行时。

## 集成方式

`app/services/toolbox.py`：

- `TOOL_DEFS`：工具元数据（仓库、许可证、固定版本、最新版本、类型、格式、子目录、匹配规则）。
- `_find_binary()`：优先读 `settings.tools.<key>_path`，否则在 `tools/<subdir>/` 按文件名匹配最新文件。
- `list_tools()`：返回安装状态、版本、大小、`KGMusicV3.db` 路径、支持的加密扩展名。
- `launch_tool()`：
  - `gui`：`subprocess.Popen` 启动桌面程序；
  - `web`：启动后轮询 3000 端口，返回 URL；
  - `link`：返回在线地址，由前端打开。
- `scan_encrypted()`：盘点目录内的加密文件（最多返回 200 条明细）。

HTTP API：

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/tools` | 工具状态 + 加密扩展名 + 酷狗数据库 |
| POST | `/api/tools/launch` | `{key}` 启动/打开工具 |
| POST | `/api/tools/scan` | `{folder}` 盘点加密文件 |

前端页面：`web/js/views/tools.js`（导航「解码工具」）。

## 更新上游时的操作

1. 从 Releases 下载新 EXE，放进对应的 `tools/<subdir>/`；文件名保留版本号即可被自动识别。
2. 若新版没有二进制（如 kugou-exporter v2），按仓库 README 构建后，把启动器可执行文件放进同一目录。
3. 更新 `app/services/toolbox.py` 的 `pinned` / `latest` / `notes`。
4. 更新本文件与 README 的版本表。

## 为什么不做「原生移植」

| 方案 | 问题 |
| --- | --- |
| Python 重写 unlock-music | 需要维护 QMC2 / KGG DB / ekey / 多平台格式，工作量大且容易随客户端升级失效 |
| 把 Go 源码编进项目 | 需要 Go 工具链，产物仍是大二进制；GPL 传染性需单独评估 |
| 内嵌 Node 跑 kugou-exporter v2 | 需要 Node 24 + node_modules，体积和启动复杂度都超过「启动器」 |

因此选择「外部程序 + 启动器 + 状态检测」，功能不缩水，项目保持轻量。
