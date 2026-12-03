"""Local HTTP server: JSON API + static web UI."""
from __future__ import annotations

import json
import mimetypes
import socket
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from .api import Api
from .config import APP_VERSION, WEB_DIR
from .classify.pipeline import BusyError

MAX_BODY = 32 * 1024 * 1024


class QuietThreadingHTTPServer(ThreadingHTTPServer):
    """A browser closing a keep-alive socket is normal, not a server error."""

    daemon_threads = True

    def handle_error(self, request, client_address):  # noqa: ANN001
        import sys

        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionResetError, ConnectionAbortedError, BrokenPipeError)):
            return
        super().handle_error(request, client_address)


class Handler(BaseHTTPRequestHandler):
    server_version = f"MusicTool/{APP_VERSION}"
    protocol_version = "HTTP/1.1"
    api: Api
    base_url = ""

    # ------------------------------------------------------------- plumbing
    def log_message(self, fmt: str, *args: Any) -> None:  # quieter console
        pass

    def _send(self, status: int, body: bytes, content_type: str, extra: dict[str, str] | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _cors(self) -> dict[str, str]:
        """Allow the local page to call the API from localhost or 127.0.0.1.

        The page may be opened as ``http://localhost:8731`` while the API is
        bound to ``127.0.0.1`` (or vice versa). That is a different origin, so
        the browser sends an OPTIONS preflight before the JSON POST.
        """
        origin = self.headers.get("Origin") or ""
        allowed = (
            origin.startswith("http://127.0.0.1")
            or origin.startswith("http://localhost")
            or origin.startswith("http://[::1]")
            or origin == "null"
        )
        if not allowed:
            return {}
        return {
            "Access-Control-Allow-Origin": origin,
            "Access-Control-Allow-Methods": "GET, POST, DELETE, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type",
            "Access-Control-Max-Age": "600",
            "Vary": "Origin",
        }

    def _json(self, data: Any, status: int = 200) -> None:
        body = json.dumps(data, ensure_ascii=False, default=str).encode("utf-8")
        # API calls use Connection: close. A local app does not benefit from
        # keep-alive enough to justify any chance that an unread/chunked body
        # desynchronises the next request on the same socket.
        extra = {"X-MusicTool": "1", "Connection": "close"}
        extra.update(self._cors())
        self._send(status, body, "application/json; charset=utf-8", extra)

    def _error(self, status: int, message: str) -> None:
        self._json({"error": message, "status": status}, status)

    def _drain(self) -> None:
        """Read the request body exactly once.

        HTTP/1.1 keeps the connection alive. If a POST handler returns without
        consuming its body, the leftover bytes are parsed as the next request
        line (``{}POST /api/...``) and BaseHTTPRequestHandler answers with a
        bogus 501 "Unsupported method". Every route must drain first.
        """
        if getattr(self, "_raw_body", None) is not None:
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except (TypeError, ValueError):
            length = 0
        if length > MAX_BODY:
            self.close_connection = True
            raise ValueError("请求体过大")
        self._raw_body = self.rfile.read(length) if length > 0 else b""

    def _body(self) -> dict[str, Any]:
        self._drain()
        raw = self._raw_body or b""
        if not raw:
            return {}
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception as exc:
            raise ValueError(f"JSON 解析失败: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("请求体必须是 JSON 对象")
        return data

    def _dispatch(self, method: str) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        try:
            self._drain()
            if path.startswith("/api/"):
                self.close_connection = True
                self._api(method, path)
            elif method in ("GET", "HEAD"):
                self._static(path)
            else:
                self._error(405, "方法不允许")
        except KeyError as exc:
            self._error(404, str(exc).strip("'"))
        except BusyError as exc:
            self._error(409, str(exc))
        except FileNotFoundError as exc:
            self._error(404, f"文件不存在: {exc}")
        except ValueError as exc:
            self._error(400, str(exc))
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            self._error(500, f"{type(exc).__name__}: {exc}")

    def do_GET(self) -> None:  # noqa: N802
        self._dispatch("GET")

    def do_HEAD(self) -> None:  # noqa: N802
        self._dispatch("HEAD")

    def do_POST(self) -> None:  # noqa: N802
        self._dispatch("POST")

    def do_DELETE(self) -> None:  # noqa: N802
        self._dispatch("DELETE")

    def do_OPTIONS(self) -> None:  # noqa: N802
        # Browsers preflight JSON POSTs when the page origin (localhost) differs
        # from the API origin (127.0.0.1). Answer with CORS instead of letting
        # BaseHTTPRequestHandler return its HTML "501 Unsupported method".
        parsed = urlparse(self.path)
        if not unquote(parsed.path).startswith("/api/"):
            return self._error(404, "not found")
        self.close_connection = True
        self.send_response(204)
        for key, value in self._cors().items():
            self.send_header(key, value)
        self.send_header("Content-Length", "0")
        self.send_header("Connection", "close")
        self.send_header("X-MusicTool", "1")
        self.end_headers()

    # ------------------------------------------------------------------ api
    def _api(self, method: str, path: str) -> None:
        api = self.api
        if path == "/api/bootstrap" and method == "GET":
            return self._json(api.bootstrap())
        if path == "/api/tracks" and method == "GET":
            return self._json(api.list_tracks(_query(self.path)))
        if path == "/api/tracks/ids" and method == "GET":
            return self._json(api.list_track_ids(_query(self.path)))
        if path.startswith("/api/tracks/") and method == "GET":
            return self._json(api.track_detail(path.rsplit("/", 1)[-1]))
        if path.startswith("/api/cover/") and method in ("GET", "HEAD"):
            data, mime = api.cover(path.rsplit("/", 1)[-1])
            return self._send(200, data, mime, {"Cache-Control": "public, max-age=86400"})
        if path == "/api/quality" and method == "POST":
            return self._json(api.quality(self._body()))
        if path == "/api/library/scan" and method == "POST":
            return self._json(api.start_scan(self._body()))
        if path == "/api/library/clear" and method == "POST":
            return self._json(api.clear_library())
        if path == "/api/models/download" and method == "POST":
            return self._json(api.download_model(self._body()))
        if path == "/api/library/folders" and method == "POST":
            payload = self._body()
            action = payload.get("action") or "add"
            if action == "remove":
                return self._json(api.remove_folder(str(payload.get("path") or "")))
            return self._json(api.add_folder(str(payload.get("path") or "")))
        if path == "/api/library/pick" and method == "POST":
            return self._json(api.pick_folder())
        if path == "/api/library/pick-file" and method == "POST":
            return self._json(api.pick_file())
        if path == "/api/playlist/read-text" and method == "POST":
            return self._json(api.read_text(self._body()))
        if path == "/api/classify" and method == "POST":
            return self._json(api.start_classify(self._body()))
        if path == "/api/classify/preview" and method == "POST":
            return self._json(api.preview_name(self._body()))
        if path == "/api/corrections" and method == "POST":
            return self._json(api.correction(self._body()))
        if path.startswith("/api/corrections/") and method == "DELETE":
            return self._json(api.clear_correction(path.rsplit("/", 1)[-1]))
        if path == "/api/manual-library" and method == "GET":
            return self._json(api.manual_library(_query(self.path)))
        if path == "/api/manual-library" and method == "POST":
            return self._json(api.save_manual_rule(self._body()))
        if path == "/api/manual-library/apply" and method == "POST":
            return self._json(api.apply_manual_library())
        if path == "/api/manual-library/clear" and method == "POST":
            return self._json(api.clear_manual_library())
        if path.startswith("/api/manual-library/") and method == "DELETE":
            return self._json(api.delete_manual_rule(path.rsplit("/", 1)[-1]))
        if path == "/api/jobs" and method == "GET":
            return self._json({"items": api.jobs.list(24)})
        if path == "/api/jobs/clear" and method == "POST":
            return self._json(api.clear_jobs())
        if path.startswith("/api/jobs/"):
            parts = path.split("/")
            if len(parts) >= 5 and parts[4] == "cancel" and method == "POST":
                return self._json({"ok": api.jobs.cancel(parts[3])})
            if len(parts) >= 5 and parts[4] == "pause" and method == "POST":
                return self._json({"ok": api.jobs.pause(parts[3])})
            if len(parts) >= 5 and parts[4] == "resume" and method == "POST":
                return self._json({"ok": api.jobs.resume(parts[3])})
            if len(parts) == 4 and method == "GET":
                return self._json(api.job(parts[3]))
        if path == "/api/report/summary" and method == "GET":
            return self._json(api.report_summary())
        if path == "/api/report/export" and method == "POST":
            return self._json(api.export_report(self._body()))
        if path == "/api/compare" and method == "POST":
            return self._json(api.compare(self._body()))
        if path == "/api/compare/lists" and method == "POST":
            return self._json(api.compare_lists(self._body()))
        if path == "/api/playlist/preview" and method == "POST":
            return self._json(api.playlist_preview(self._body()))
        if path == "/api/playlist/export" and method == "POST":
            return self._json(api.playlist_export(self._body()))
        if path == "/api/playlist/copy" and method == "POST":
            return self._json(api.playlist_copy(self._body()))
        if path == "/api/diagnose" and method in ("GET", "POST"):
            payload = {} if method == "GET" else self._body()
            return self._json(api.diagnose(payload))
        if path == "/api/organize/plan" and method == "POST":
            return self._json(api.organize_plan(self._body()))
        if path == "/api/organize/execute" and method == "POST":
            return self._json(api.organize_execute(self._body()))
        if path == "/api/convert/plan" and method == "POST":
            return self._json(api.convert_plan(self._body()))
        if path == "/api/convert/execute" and method == "POST":
            return self._json(api.convert_execute(self._body()))
        if path == "/api/tools" and method == "GET":
            return self._json(api.tools())
        if path == "/api/tools/launch" and method == "POST":
            return self._json(api.launch_tool(self._body()))
        if path == "/api/tools/scan" and method == "POST":
            return self._json(api.scan_encrypted(self._body()))
        if path == "/api/tools/stop" and method == "POST":
            return self._json(api.stop_tool(self._body()))
        if path == "/api/tools/download" and method == "POST":
            return self._json(api.download_tool(self._body()))
        if path == "/api/app/quit" and method == "POST":
            return self._json(api.quit())
        if path == "/api/settings" and method == "GET":
            return self._json({"settings": api.settings()})
        if path == "/api/settings" and method == "POST":
            return self._json(api.update_settings(self._body()))
        if path == "/api/settings/reset" and method == "POST":
            return self._json(api.reset_settings())
        return self._error(404, f"接口不存在: {path}")

    # --------------------------------------------------------------- static
    def _page_base(self) -> str:
        """Build the API base from the page's own Host header.

        A page opened at http://localhost:8731 must call localhost, not
        127.0.0.1, otherwise every JSON POST becomes a cross-origin preflight.
        """
        host = (self.headers.get("Host") or "").strip()
        lowered = host.lower()
        if lowered.startswith(("127.0.0.1:", "localhost:", "[::1]:")):
            return f"http://{host}"
        return (self.base_url or "").rstrip("/")

    def _static(self, path: str) -> None:
        relative = "index.html" if path in ("/", "") else path.lstrip("/")
        candidate = (WEB_DIR / relative).resolve()
        try:
            candidate.relative_to(WEB_DIR.resolve())
        except ValueError:
            return self._error(403, "禁止访问")
        if not candidate.is_file():
            return self._error(404, "页面不存在")
        mime = mimetypes.guess_type(str(candidate))[0] or "application/octet-stream"
        if mime.startswith("text/") or mime in ("application/javascript", "image/svg+xml"):
            mime += "; charset=utf-8"
        body = candidate.read_bytes()
        if relative == "index.html":
            base = self._page_base()
            if base:
                marker = b"</head>"
                inject = (
                    f'<script>window.__MUSICTOOL_BASE__="{base}";</script>'
                ).encode("utf-8")
                if marker in body:
                    body = body.replace(marker, inject + marker, 1)
        self._send(200, body, mime)


def _query(raw: str) -> dict[str, str]:
    from urllib.parse import parse_qs
    parsed = urlparse(raw)
    return {key: values[0] for key, values in parse_qs(parsed.query).items() if values}


class MusicServer:
    def __init__(self, api: Api, host: str = "127.0.0.1", port: int = 8731) -> None:
        self.api = api
        self.host = host
        self.port = port
        self.httpd: ThreadingHTTPServer | None = None
        self.thread: threading.Thread | None = None

    def start(self) -> str:
        handler = type("BoundHandler", (Handler,), {"api": self.api})
        try:
            self.httpd = QuietThreadingHTTPServer((self.host, self.port), handler)
        except OSError:
            self.httpd = QuietThreadingHTTPServer((self.host, 0), handler)
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        handler.base_url = f"http://{self.host}:{self.port}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, name="musictool-http", daemon=True)
        self.thread.start()
        return f"http://{self.host}:{self.port}/"

    def stop(self) -> None:
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=2)


