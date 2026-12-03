"""Small pywebview bridge: window controls and shell integration."""
from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import webbrowser
from pathlib import Path


def _own_window() -> int | None:
    """Return this process' visible top-level window handle (Windows only)."""
    if sys.platform != "win32":
        return None
    try:
        user32 = ctypes.windll.user32
        pid = os.getpid()
        found: list[int] = []

        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def callback(hwnd, _lparam):
            if not user32.IsWindowVisible(hwnd):
                return True
            owner = ctypes.c_ulong()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
            if owner.value != pid:
                return True
            rect = ctypes.create_string_buffer(16)
            user32.GetWindowRect(hwnd, rect)
            left, top, right, bottom = ctypes.cast(rect, ctypes.POINTER(ctypes.c_long * 4)).contents
            if right - left > 400 and bottom - top > 300:
                found.append(int(hwnd))
                return False
            return True

        user32.EnumWindows(callback, 0)
        return found[0] if found else None
    except Exception:
        return None


def _toggle_maximize() -> dict:
    """Maximize when normal, restore when already maximized."""
    hwnd = _own_window()
    if hwnd:
        try:
            user32 = ctypes.windll.user32
            maximized = bool(user32.IsZoomed(hwnd))
            user32.ShowWindow(hwnd, 9 if maximized else 3)  # SW_RESTORE / SW_MAXIMIZE
            return {"ok": True, "maximized": not maximized}
        except Exception:
            pass
    import webview
    window = webview.active_window()
    if window is None:
        return {"ok": False, "maximized": False}
    try:
        window.maximize()
        return {"ok": True, "maximized": True}
    except Exception:
        return {"ok": False, "maximized": False}


class Bridge:
    def __init__(self, url: str, api: object | None = None) -> None:
        self.url = url
        self.api = api

    def pick_folder(self) -> dict:
        if self.api is None:
            return {"path": ""}
        return self.api.pick_folder()

    def pick_file(self) -> dict:
        if self.api is None:
            return {"path": ""}
        return self.api.pick_file()

    def add_folder(self, path: str) -> dict:
        if self.api is None:
            return {"paths": []}
        return self.api.add_folder(path)

    def remove_folder(self, path: str) -> dict:
        if self.api is None:
            return {"paths": []}
        return self.api.remove_folder(path)

    def open_external(self, url: str) -> bool:
        if not url.lower().startswith(("http://", "https://")):
            return False
        webbrowser.open(url)
        return True

    def open_path(self, path: str) -> bool:
        target = Path(path)
        if not target.exists():
            return False
        try:
            if sys.platform == "win32":
                os.startfile(str(target))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(target)])
            else:
                subprocess.Popen(["xdg-open", str(target)])
            return True
        except Exception:
            return False

    def toggle_maximize(self) -> dict:
        return _toggle_maximize()

    def window(self, action: str) -> bool:
        import webview
        if action == "maximize":
            return bool(_toggle_maximize().get("ok"))
        window = webview.active_window()
        if window is None:
            return False
        try:
            if action == "minimize":
                window.minimize()
            elif action == "close":
                window.destroy()
            else:
                return False
            return True
        except Exception:
            return False

    def app_info(self) -> dict:
        return {"url": self.url, "platform": sys.platform, "python": sys.version.split()[0]}
