"""MusicTool 3.0 entry point.

Usage:
    python main.py            # pywebview desktop window (WebView2)
    python main.py --web      # serve only, open in the default browser
"""
from __future__ import annotations

import argparse
import logging
import sys
import time
import webbrowser
from logging.handlers import RotatingFileHandler
from pathlib import Path

from app.api import Api
from app.config import APP_NAME, APP_VERSION, app_home
from app.server import MusicServer
from app.store import Store


def _set_dpi_awareness() -> None:
    """Keep window geometry in physical pixels so saved sizes restore exactly."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        # PROCESS_PER_MONITOR_DPI_AWARE; older Windows falls back below.
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            import ctypes

            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _find_app_window(title: str, timeout: float = 12.0) -> int:
    """Find this process's real top-level window, not a tiny helper or another instance."""
    if sys.platform != "win32":
        return 0
    import ctypes
    import os
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    own_pid = os.getpid()
    found = {"hwnd": 0}

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def callback(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value != own_pid:
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if not length:
            return True
        buffer = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buffer, length + 1)
        if buffer.value != title:
            return True
        rect = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        if rect.right - rect.left < 400 or rect.bottom - rect.top < 300:
            return True
        found["hwnd"] = hwnd
        return False

    deadline = time.time() + timeout
    while time.time() < deadline:
        user32.EnumWindows(callback, 0)
        if found["hwnd"]:
            return found["hwnd"]
        time.sleep(0.15)
    return 0


def _work_area() -> tuple[int, int, int, int]:
    """Return the primary work area as (left, top, right, bottom)."""
    if sys.platform != "win32":
        return (0, 0, 1536, 864)
    import ctypes
    from ctypes import wintypes

    area = wintypes.RECT()
    ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(area), 0)
    return area.left, area.top, area.right, area.bottom


def _saved_window_size() -> tuple[int, int, int | None, int | None]:
    """Restore the last normal window geometry, clamped to the current screen."""
    try:
        from app.config import load_settings

        ui = load_settings().get("ui") or {}
        width = int(ui.get("window_width") or 0)
        height = int(ui.get("window_height") or 0)
        x = ui.get("window_x")
        y = ui.get("window_y")
        if width < 900 or height < 560:
            return 1240, 760, None, None
        try:
            import ctypes

            scale = max(1.0, ctypes.windll.user32.GetDpiForSystem() / 96.0)
        except Exception:
            scale = 1.0
        # Stored size is the native outer rect; pywebview/create_window uses
        # logical units, so convert back by the current DPI scale.
        left, top, right, bottom = _work_area()
        max_w = max(1180, round((right - left) / scale))
        max_h = max(720, round((bottom - top) / scale))
        width = max(1180, min(round(width / scale), max_w))
        height = max(720, min(round(height / scale), max_h))
        return width, height, None, None
    except Exception:
        return 1240, 760, None, None


def _save_window_size(window) -> None:
    """Persist normal (not maximized) outer geometry after a resize/close."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes

        hwnd = _find_app_window(f"{APP_NAME} · 音乐语种管理", timeout=0.3)
        if not hwnd:
            return
        user32 = ctypes.windll.user32
        if user32.IsZoomed(hwnd):
            return
        rect = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        width, height = rect.right - rect.left, rect.bottom - rect.top
        if width < 900 or height < 560:
            return
        from app.config import load_settings, save_settings

        settings = load_settings(force=True)
        ui = settings.setdefault("ui", {})
        ui["window_width"] = width
        ui["window_height"] = height
        save_settings(settings)
        logging.getLogger("musictool").info("resize: saved geometry %sx%s at %s,%s", width, height, rect.left, rect.top)
    except Exception as exc:
        logging.getLogger("musictool").warning("resize: save failed: %s", exc)


def _enable_native_resize(title: str, geometry: tuple[int, int, int, int] | None = None) -> None:
    """Give the frameless window a native resize border and restore/center it."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        hwnd = _find_app_window(title)
        if not hwnd:
            logging.getLogger("musictool").warning("resize: window not found")
            return
        # WinForms applies FormBorderStyle.None after the window is created; wait
        # for the first show before adding the native frame back.
        time.sleep(0.8)
        hwnd = _find_app_window(title, timeout=3.0) or hwnd
        GWL_STYLE = -16
        WS_THICKFRAME = 0x00040000
        WS_MAXIMIZEBOX = 0x00010000
        WS_MINIMIZEBOX = 0x00020000
        style = user32.GetWindowLongW(hwnd, GWL_STYLE)
        user32.SetWindowLongW(hwnd, GWL_STYLE, style | WS_THICKFRAME | WS_MAXIMIZEBOX | WS_MINIMIZEBOX)
        SWP_NOMOVE, SWP_NOSIZE, SWP_NOZORDER, SWP_FRAMECHANGED, SWP_NOACTIVATE = 0x0002, 0x0001, 0x0004, 0x0020, 0x0010
        user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED)

        # Restore the exact outer geometry from the previous normal window.
        if geometry is not None:
            gx, gy, gw, gh = geometry
            user32.SetWindowPos(hwnd, 0, gx, gy, gw, gh, SWP_NOZORDER | SWP_NOACTIVATE)
            logging.getLogger("musictool").info("resize: restored geometry %sx%s at %s,%s", gw, gh, gx, gy)
            return
        rect = wintypes.RECT()
        area = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(area), 0)  # SPI_GETWORKAREA
        width = rect.right - rect.left
        height = rect.bottom - rect.top
        x = area.left + max(0, (area.right - area.left - width) // 2)
        y = area.top + max(0, (area.bottom - area.top - height) // 2)
        user32.SetWindowPos(hwnd, 0, x, y, 0, 0, SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)
        logging.getLogger("musictool").info("resize: native thick frame enabled; centered at %s,%s", x, y)
    except Exception as exc:  # resize is a usability enhancement, never fatal
        logging.getLogger("musictool").warning("resize: %s", exc)


def setup_logging() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    log_dir = app_home() / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stdout)]
    try:
        handlers.append(RotatingFileHandler(log_dir / "app.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8"))
    except Exception:
        pass
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        handlers=handlers,
    )
    logging.getLogger("werkzeug").setLevel(logging.WARNING)


def _musictool_on_port(port: int) -> str:
    """Return the URL when the port already serves MusicTool, else an empty string."""
    import json
    import urllib.request

    url = f"http://127.0.0.1:{port}"
    try:
        with urllib.request.urlopen(url + "/api/bootstrap", timeout=1.2) as response:
            payload = json.loads(response.read().decode("utf-8"))
        if str(payload.get("app", {}).get("name", "")).lower() == APP_NAME.lower():
            return url
    except Exception:
        return ""
    return ""


def main() -> int:
    parser = argparse.ArgumentParser(description=f"{APP_NAME} {APP_VERSION}")
    parser.add_argument("--web", action="store_true", help="只启动本地服务并用浏览器打开")
    parser.add_argument("--port", type=int, default=8731, help="本地服务端口（默认 8731，占用时自动换端口）")
    parser.add_argument("--no-window", action="store_true", help="同 --web，不自动打开浏览器")
    parser.add_argument("--multi", action="store_true", help="允许同一数据目录启动多个实例（仅调试用）")
    args = parser.parse_args()

    _set_dpi_awareness()
    setup_logging()
    log = logging.getLogger("musictool")
    log.info("%s %s starting", APP_NAME, APP_VERSION)

    from app import instance

    lock = None if args.multi else instance.acquire()
    if lock is None and not args.multi:
        log.warning("another instance is already running")
        instance.show_already_running()
        return 1
    if not args.multi:
        running_url = _musictool_on_port(args.port)
        if running_url:
            log.warning("port %s already serves MusicTool: %s", args.port, running_url)
            instance.show_already_running(running_url)
            instance.release(lock)
            return 1

    store = Store()
    from app.classify.pipeline import JobManager

    jobs = JobManager()
    api = Api(store, jobs)
    server = MusicServer(api, port=args.port)
    url = server.start()
    if lock is not None:
        instance.publish(lock, url)
    log.info("本地服务：%s", url)
    print(f"\n{APP_NAME} {APP_VERSION}\n  界面地址: {url}\n  数据目录: {app_home()}\n")

    try:
        if args.web or args.no_window:
            if not args.no_window:
                webbrowser.open(url)
            while True:
                time.sleep(0.5)
        else:
            import webview
            from app.bridge import Bridge

            webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
            import threading

            saved_width, saved_height, saved_x, saved_y = _saved_window_size()
            window_kwargs = {
                "width": saved_width,
                "height": saved_height,
                "min_size": (1180, 720),
                "frameless": True,
                "resizable": True,
                "easy_drag": False,
                "background_color": "#080d1a",
                "js_api": Bridge(url, api),
            }
            window = webview.create_window(
                f"{APP_NAME} · 音乐语种管理",
                url,
                **window_kwargs,
            )

            save_timer = {"handle": None}

            def schedule_geometry_save(*_args):
                if save_timer["handle"] is not None:
                    save_timer["handle"].cancel()
                timer = threading.Timer(0.8, lambda: _save_window_size(window))
                timer.daemon = True
                timer.start()
                save_timer["handle"] = timer

            window.events.resized += schedule_geometry_save
            window.events.closed += lambda *_args: _save_window_size(window)
            geometry = (saved_x, saved_y, saved_width, saved_height) if saved_x is not None and saved_y is not None else None
            webview.start(
                _enable_native_resize,
                (f"{APP_NAME} · 音乐语种管理", geometry),
                gui="edgechromium",
                storage_path=str(app_home() / "webview"),
                private_mode=False,
            )
    except KeyboardInterrupt:
        log.info("interrupted")
    except Exception as exc:  # noqa: BLE001
        log.exception("桌面窗口启动失败，回退到浏览器：%s", exc)
        webbrowser.open(url)
        while True:
            time.sleep(0.5)
    finally:
        server.stop()
        store.close()
        if lock is not None:
            instance.release(lock)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())








