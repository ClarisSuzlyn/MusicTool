"""Single-instance guard.

Starting a second copy on the same port is what produced the confusing
``501 Unsupported method ('POST')`` pages: the window and the API could belong
to different processes. Keep one owner per data directory instead.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import IO

from .config import app_home


def _lock_path() -> Path:
    return app_home() / "instance.lock"


def _message_path() -> Path:
    return app_home() / "instance.json"


def acquire() -> IO[str] | None:
    """Return a lock handle, or None when another instance is already running."""
    path = _lock_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = open(path, "a+", encoding="utf-8")
    if sys.platform != "win32":
        return handle
    try:
        import msvcrt

        handle.seek(0, os.SEEK_END)
        if handle.tell() == 0:
            handle.write(" ")
            handle.flush()
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        handle.close()
        return None
    return handle


def publish(handle: IO[str], url: str) -> None:
    payload = {"pid": os.getpid(), "url": url}
    try:
        _message_path().write_text(json.dumps(payload), encoding="utf-8")
    except OSError:
        pass


def existing() -> dict:
    try:
        return json.loads(_message_path().read_text(encoding="utf-8"))
    except Exception:
        return {}


def show_already_running(url: str = "") -> None:
    info = existing()
    target = url or info.get("url", "")
    detail = f"\n\n已在运行：{target}" if target else ""
    message = (
        "MusicTool 已经有一个实例在运行。\n\n"
        "请先关闭已打开的 MusicTool 窗口（或结束残留的 python.exe），再重新启动。"
        + detail
    )
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(None, message, "MusicTool 已在运行", 0x40)
            return
        except Exception:
            pass
    print(message)


def release(handle: IO[str] | None) -> None:
    if handle is None:
        return
    try:
        if sys.platform == "win32":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
    except OSError:
        pass
    try:
        handle.close()
    except OSError:
        pass
