# 第三方项目与致谢

MusicTool 的实现建立在这些开源项目之上。仓库**不提交**它们的二进制、模型或源码副本；需要时通过官方链接获取，或放在本地 `tools/`（已被 `.gitignore` 排除）。

## 直接集成的工具（可选）

| 项目 | 作者 | 许可证 | 用途 | 集成方式 |
|---|---|---|---|---|
| [Kugo-Music-Converter](https://github.com/skxxxkx666/Kugo-Music-Converter) | skxxxkx666 | GPL-3.0 | 酷狗/QQ 音乐等加密音频转 MP3/FLAC | 外部启动器，不修改、不静态链接 |
| [kugou-exporter](https://github.com/Steven-Qiang/kugou-exporter) | Steven-Qiang | MIT | 导出酷狗歌单 / 生成本地索引 | 外部启动器（本地 Web，默认端口 3000） |
| [GoMusic](https://github.com/Bistutu/GoMusic) | Bistutu | MIT | 歌单迁移与文本导出 | 打开官方在线版，不内置 |

说明：

- 解密能力取决于酷狗/QQ 音乐客户端版本、账号与 VIP 权限，本项目不绕过任何权限。
- 三个工具都是**可选增强**，不安装也不影响扫描、分类、审核、分拣、普通转码和报告。
- `tools/` 目录不会提交到 Git；`docs/UPSTREAMS.md` 记录了版本、下载地址和更新方式。

## 运行时依赖

| 依赖 | 许可证 | 用途 |
|---|---|---|
| [FFmpeg](https://ffmpeg.org/) | LGPL-2.1+ / GPL（取决于构建） | 解码、转码；仓库不附带二进制 |
| [OpenAI Whisper](https://github.com/openai/whisper) | MIT | 语音语种识别与转录 |
| [PyTorch](https://pytorch.org/) | BSD-3-Clause | Whisper 推理与 CUDA 加速 |
| [pywebview](https://pywebview.flowrl.com/) | BSD-3-Clause | 桌面窗口 / WebView2 容器 |
| [mutagen](https://github.com/quodlibet/mutagen) | GPL-2.0-or-later | 音频标签与封面读取 |
| [PyYAML](https://pyyaml.org/) | MIT | 配置读写 |
| [NumPy](https://numpy.org/) | BSD-3-Clause | 音频能量计算 |
| [openpyxl](https://openpyxl.readthedocs.io/) | MIT | Excel 导出 |
| [python-docx](https://python-docx.readthedocs.io/) | MIT | Word 导出 |
| [pytest](https://pytest.org/) | MIT | 测试（开发依赖） |

## 参考与灵感

- 原项目 `ClarisSuzlyn/MusicTool` 的歌单比对、分类流程与业务参数由作者整理；新版在保留这些业务意图的前提下重写了实现与界面。
- Whisper 的多窗口采样、`detect_language` 与 `no_speech` 用法参考了 OpenAI Whisper 官方示例和社区实践。
- 感谢上述项目的作者与维护者，以及所有提交 issue、测试反馈的人。

## 关于 GitHub 的 @ 提及

GitHub 的 `@用户名` 只是在 issue/评论里提及某个人或组织，**不会自动引入代码、下载 release 或安装依赖**。复用第三方项目的正确方式是：

1. 在文档中给出仓库链接与许可证；
2. 用 `pip` / `npm` 等包管理器声明依赖；
3. 需要二进制时链接到官方 Releases，由用户自行下载；
4. 需要源码级复用时使用 git submodule 或 fork，并遵守对应许可证。

因此本项目采用“链接 + 可选启动器”的方式，而不是把上游程序提交进仓库。

## 许可证提示

本仓库代码以 MIT 发布（见 `LICENSE`）。第三方依赖仍遵循各自许可证；其中 `mutagen` 为 GPL-2.0-or-later，若再分发包含它的组合程序，请自行确认许可证兼容性。仓库不包含 FFmpeg、Whisper 模型和上述工具二进制。
