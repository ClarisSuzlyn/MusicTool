"""Integration with the open-source desktop tools the old project relied on.

We intentionally keep those projects as *external* processes instead of copying
their source into this repository:

* Kugo-Music-Converter (GPL-3.0) is a Wails desktop app; its decryption engine
  (unlock-music) is a large Go codebase and a Python re-implementation would be
  both fragile and license-sensitive.
* kugou-exporter (MIT) v2.x ships source only; v1.1.1 is the last Windows
  binary, kept here as a convenience.
* GoMusic (MIT) is a hosted Go web app for playlist migration.

This module discovers the bundled binaries, reports their status, launches
them, and can inventory encrypted files so the UI can hand them over.
"""
from __future__ import annotations

import hashlib
import logging
import os
import re
import socket
import subprocess
import threading
import time
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

from ..config import TOOLS_DIR, app_home, user_tools_dir

log = logging.getLogger("musictool.tools")

_PROCS: dict[str, subprocess.Popen] = {}
_PROCS_LOCK = threading.Lock()


def _pid_on_port(port: int) -> int:
    try:
        output = subprocess.check_output(
            ["netstat", "-ano", "-p", "tcp"], text=True, timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception:
        return 0
    suffix = f":{port}"
    for line in output.splitlines():
        parts = line.split()
        if len(parts) < 5 or parts[-2] != "LISTENING":
            continue
        local = parts[1]
        if not local.endswith(suffix):
            continue
        try:
            return int(parts[-1])
        except ValueError:
            continue
    return 0


def _image_name(pid: int) -> str:
    try:
        output = subprocess.check_output(
            ["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
            text=True, timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return output.strip().strip('"').split('","')[0].lower()
    except Exception:
        return ""

ENCRYPTED_EXTENSIONS = {
    ".kgg", ".kgm", ".kgma", ".vpr",
    ".ncm", ".kwm",
    ".mflac", ".mgg",
    ".qmc0", ".qmc2", ".qmc3", ".qmc4", ".qmc6", ".qmc8",
    ".qmcflac", ".qmcogg", ".tkm",
}

# Versions verified against the upstream GitHub releases on 2026-11-30.
TOOL_DEFS: list[dict[str, Any]] = [
    {
        "key": "kugo_converter",
        "name": "Kugo Music Converter",
        "label": "加密音频转换器",
        "repo": "https://github.com/skxxxkx666/Kugo-Music-Converter",
        "license": "GPL-3.0",
        "pinned": "v0.6.1",
        "latest": "v0.6.1",
        "kind": "gui",
        "description": "酷狗 KGG / KGM / KGMA / VPR、网易云 NCM、酷我 KWM、QQ 音乐 MFLAC / MGG / QMC 批量解密，并转 MP3 / FLAC / WAV。",
        "notes": "KGG/KGM/KGMA 能否解密取决于酷狗客户端版本、登录账号与 VIP 权限；KGMusicV3.db 存在只代表客户端装过，不保证权限仍有效。新版 MFLAC/MGG 需要登录的 QQ 音乐客户端。工具只在本机运行，不绕过账号权限。",
        "formats": ["KGG", "KGM", "KGMA", "VPR", "NCM", "KWM", "MFLAC", "MGG", "QMC"],
        "subdir": "kugo-converter",
        "pattern": r"Kugo-Music-Converter.*\.exe$",
        "download_url": "https://github.com/skxxxkx666/Kugo-Music-Converter/releases/download/v0.6.1/Kugo-Music-Converter-v0.6.1-windows-amd64.exe",
        "asset_name": "Kugo-Music-Converter-v0.6.1-windows-amd64.exe",
        "expected_size": 48712192,
        "sha256": "0074f68e56786f2cc6097d41712917217f45d55ce3d722e81cd8b1e6028c29fc",
    },
    {
        "key": "kugou_exporter",
        "name": "kugou-exporter",
        "label": "酷狗歌单导出",
        "repo": "https://github.com/Steven-Qiang/kugou-exporter",
        "license": "MIT",
        "pinned": "v1.1.1",
        "latest": "v2.0.0（仅源码）",
        "kind": "web",
        "port": 3000,
        "description": "导出酷狗歌单为 XiaoMusic / JSON / CSV，内置代理链接；v2 重构为多用户 + 多酷狗账号的 Node 应用。",
        "notes": "上游 v2.0.0 没有发布 Windows 二进制，这里内置的是最后一个官方 v1.1.1 二进制；v2 需按仓库 README 用 Node 24 + pnpm 自行构建。",
        "formats": ["XiaoMusic", "JSON", "CSV"],
        "subdir": "kugou-exporter",
        "pattern": r"kugou-exporter.*\.exe$",
        "download_url": "https://github.com/Steven-Qiang/kugou-exporter/releases/download/v1.1.1/kugou-exporter-win-v1.1.1.exe",
        "asset_name": "kugou-exporter-win-v1.1.1.exe",
        "expected_size": 30201294,
    },
    {
        "key": "gomusic",
        "name": "GoMusic",
        "label": "歌单迁移 / 导出文本",
        "repo": "https://github.com/Bistutu/GoMusic",
        "license": "MIT",
        "pinned": "",
        "latest": "在线版（无 release）",
        "kind": "link",
        "url": "https://music.unmeta.cn",
        "description": "把网易云 / QQ / 酷狗等八个平台的公开歌单导出为文本，再交给 TuneMyMusic 等工具迁移。",
        "notes": "官方是 Go 自托管 Web 应用，没有 Windows 发布包；这里直接打开官方在线版，不需要下载或登录音乐账号。",
        "formats": ["TXT"],
    },
]


def _human_size(value: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if abs(value) < 1024 or unit == "GB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024
    return f"{value:.1f} GB"


def download_tool(
    settings: dict[str, Any],
    key: str,
    progress=None,
    cancel: threading.Event | None = None,
    pause: threading.Event | None = None,
) -> dict[str, Any]:
    """Download the pinned upstream binary into tools/<subdir>/.

    Supports Range resume via a ``.part`` file, pause and cancel.  The caller
    is responsible for running this in a background job.
    """
    tool = next((t for t in TOOL_DEFS if t["key"] == key), None)
    if tool is None:
        raise KeyError(f"未知工具：{key}")
    url = str(tool.get("download_url") or "")
    if not url:
        raise ValueError(f"{tool['label']} 需要到上游仓库手动下载")
    asset = str(tool.get("asset_name") or Path(url).name)
    subdir = user_tools_dir() / str(tool.get("subdir") or key)
    subdir.mkdir(parents=True, exist_ok=True)
    target = subdir / asset
    expected = int(tool.get("expected_size") or 0)

    if target.is_file():
        if not expected or target.stat().st_size == expected:
            return {"path": str(target), "size": target.stat().st_size, "cached": True}

    part = target.with_name(target.name + ".part")
    if target.is_file() and not part.exists():
        target.replace(part)

    offset = part.stat().st_size if part.is_file() else 0
    if expected and offset > expected:
        part.unlink(missing_ok=True)
        offset = 0
    if expected and offset == expected:
        os.replace(part, target)
        return {"path": str(target), "size": expected, "cached": False}

    headers = {"User-Agent": "MusicTool/3.0"}
    if offset:
        headers["Range"] = f"bytes={offset}-"
    request = Request(url, headers=headers)
    started = time.time()
    downloaded = offset
    total = expected
    try:
        with urlopen(request, timeout=60) as response:
            length = int(response.headers.get("Content-Length") or 0)
            if not total:
                total = offset + length
            mode = "ab" if offset else "wb"
            with open(part, mode) as handle:
                while True:
                    if cancel is not None and cancel.is_set():
                        raise InterruptedError("下载已取消")
                    if pause is not None and pause.is_set():
                        while pause.is_set():
                            if cancel is not None and cancel.is_set():
                                raise InterruptedError("下载已取消")
                            time.sleep(0.2)
                    chunk = response.read(256 * 1024)
                    if not chunk:
                        break
                    handle.write(chunk)
                    downloaded += len(chunk)
                    elapsed = max(0.1, time.time() - started)
                    speed = downloaded / elapsed
                    percent = 0 if not total else min(99, max(1, int(downloaded * 100 / total)))
                    detail = f"{_human_size(downloaded)} / {_human_size(total)} · {_human_size(speed)}/s"
                    if progress:
                        progress(percent, 100, detail)
    except InterruptedError:
        part.unlink(missing_ok=True)
        raise
    except Exception:
        # keep .part for a later resume
        raise

    if expected and part.stat().st_size != expected:
        raise ValueError(f"下载不完整：{part.stat().st_size} / {expected} 字节")
    if tool.get("sha256"):
        digest = hashlib.sha256()
        with open(part, "rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        if digest.hexdigest().lower() != str(tool["sha256"]).lower():
            part.unlink(missing_ok=True)
            raise ValueError("SHA-256 校验失败，请重新下载")
    os.replace(part, target)
    return {"path": str(target), "size": target.stat().st_size, "cached": False}


def _find_binary(tool: dict[str, Any], settings: dict[str, Any]) -> Path | None:
    override = str((settings.get("tools") or {}).get(f"{tool['key']}_path") or "").strip()
    if override:
        path = Path(override).expanduser()
        if path.is_file():
            return path
    matches: list[Path] = []
    for base in (user_tools_dir(), TOOLS_DIR):
        subdir = base / tool.get("subdir", "")
        if not subdir.is_dir():
            continue
        matches.extend(
            p for p in subdir.iterdir()
            if p.is_file() and not p.name.endswith(".part")
            and re.search(tool["pattern"], p.name, re.I)
        )
    if matches:
        return max(matches, key=lambda p: p.stat().st_mtime)
    return None


def _version_from_name(path: Path) -> str:
    match = re.search(r"v?(\d+\.\d+(?:\.\d+)?)", path.name)
    return f"v{match.group(1)}" if match else ""


def _port_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.4):
            return True
    except OSError:
        return False


def _kgm_db() -> Path | None:
    candidates = [
        Path(os.environ.get("APPDATA", "")) / "KuGou8" / "KGMusicV3.db",
        Path(os.environ.get("APPDATA", "")) / "Kugou" / "KGMusicV3.db",
        Path(os.environ.get("LOCALAPPDATA", "")) / "KuGou8" / "KGMusicV3.db",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def list_tools(settings: dict[str, Any]) -> dict[str, Any]:
    db = _kgm_db()
    items: list[dict[str, Any]] = []
    for tool in TOOL_DEFS:
        item = {
            "key": tool["key"],
            "name": tool["name"],
            "label": tool["label"],
            "repo": tool["repo"],
            "license": tool["license"],
            "pinned": tool["pinned"],
            "latest": tool["latest"],
            "kind": tool["kind"],
            "description": tool["description"],
            "notes": tool["notes"],
            "formats": tool["formats"],
            "installed": False,
            "path": "",
            "version": "",
            "url": tool.get("url", ""),
            "running": False,
            "can_download": bool(tool.get("download_url")),
            "download_size": int(tool.get("expected_size") or 0),
            "partial_bytes": 0,
        }
        if tool["kind"] == "link":
            item["installed"] = True
        else:
            path = _find_binary(tool, settings)
            if path:
                item["installed"] = True
                item["path"] = str(path)
                item["version"] = _version_from_name(path) or tool["pinned"]
                item["size"] = path.stat().st_size
            if tool.get("download_url"):
                part = user_tools_dir() / str(tool.get("subdir") or tool["key"]) / (str(tool.get("asset_name")) + ".part")
                if part.is_file():
                    item["partial_bytes"] = part.stat().st_size
        process = _PROCS.get(tool["key"])
        running = bool(process and process.poll() is None)
        if not running and tool["kind"] == "web":
            running = _port_open(int(tool.get("port", 3000)))
        item["running"] = running
        items.append(item)
    return {
        "items": items,
        "encrypted_extensions": sorted(ENCRYPTED_EXTENSIONS),
        "kgm_db": str(db) if db else "",
        "tools_dir": str(TOOLS_DIR),
        "checked_at": "2026-11-30",
    }


def launch_tool(settings: dict[str, Any], key: str) -> dict[str, Any]:
    tool = next((t for t in TOOL_DEFS if t["key"] == key), None)
    if tool is None:
        raise KeyError(f"未知工具：{key}")
    if tool["kind"] == "link":
        return {"ok": True, "url": tool["url"], "message": "已在浏览器中打开 GoMusic 在线版"}

    path = _find_binary(tool, settings)
    if not path:
        raise FileNotFoundError(f"{tool['label']} 尚未安装，请查看工具卡片中的下载说明")
    if tool["kind"] == "web":
        port = int(tool.get("port", 3000))
        process = _PROCS.get(key)
        log_path = app_home() / "logs" / "kugou-exporter.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        if not _port_open(port):
            with open(log_path, "ab") as log_file:
                process = subprocess.Popen(
                    [str(path)],
                    cwd=str(path.parent),
                    close_fds=True,
                    stdin=subprocess.DEVNULL,
                    stdout=log_file,
                    stderr=subprocess.STDOUT,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
                    | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
                )
            with _PROCS_LOCK:
                _PROCS[key] = process
            deadline = time.time() + 10
            while time.time() < deadline and not _port_open(port):
                time.sleep(0.3)
        url = f"http://127.0.0.1:{port}"
        return {
            "ok": True,
            "url": url,
            "running": True,
            "log": str(log_path),
            "message": f"歌单导出工具已启动：{url}（后台运行，日志在 logs/kugou-exporter.log）",
        }

    process = subprocess.Popen([str(path)], cwd=str(path.parent), close_fds=True)
    with _PROCS_LOCK:
        _PROCS[key] = process
    return {"ok": True, "running": True, "message": "转换器已启动，把加密文件或整个文件夹拖进窗口即可"}


def stop_tool(settings: dict[str, Any], key: str) -> dict[str, Any]:
    tool = next((t for t in TOOL_DEFS if t["key"] == key), None)
    if tool is None:
        raise KeyError(f"未知工具：{key}")
    with _PROCS_LOCK:
        process = _PROCS.get(key)
    stopped = False
    if process and process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=4)
        except subprocess.TimeoutExpired:
            process.kill()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                pass
        stopped = True
    with _PROCS_LOCK:
        _PROCS.pop(key, None)
    message = "工具已停止"
    if not stopped and tool["kind"] == "web":
        port = int(tool.get("port", 3000))
        pid = _pid_on_port(port)
        image = _image_name(pid) if pid else ""
        if pid and ("kugou" in image or "node" in image):
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                capture_output=True, timeout=10,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            stopped = True
            message = f"已停止监听 {port} 端口的导出工具（PID {pid}）"
        elif _port_open(port):
            message = f"{port} 端口被另一个程序占用，本程序无法停止它；请关闭它的控制台窗口"
    return {"ok": True, "stopped": stopped, "running": False, "message": message}


def scan_encrypted(folder: str) -> dict[str, Any]:
    root = Path(folder).expanduser()
    if not root.is_dir():
        raise FileNotFoundError(f"目录不存在：{folder}")
    items: list[dict[str, Any]] = []
    by_ext: dict[str, int] = {}
    total = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        for name in filenames:
            ext = Path(name).suffix.lower()
            if ext not in ENCRYPTED_EXTENSIONS:
                continue
            full = Path(dirpath) / name
            try:
                size = full.stat().st_size
            except OSError:
                continue
            total += 1
            by_ext[ext] = by_ext.get(ext, 0) + 1
            if len(items) < 200:
                items.append({"name": name, "path": str(full), "ext": ext, "size": size})
    return {"folder": str(root), "total": total, "by_ext": by_ext, "items": items, "truncated": total > len(items)}
