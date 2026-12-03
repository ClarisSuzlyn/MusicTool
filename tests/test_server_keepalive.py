"""HTTP transport regression: API responses must never leave a dirty socket.

An unread POST body used to make the next request on a keep-alive connection
parse as ``{}POST /api/...`` and return a bogus 501. API responses now close the
connection, so a new request always gets a clean socket.
"""

from __future__ import annotations

import json
import socket

from app.api import Api
from app.classify.pipeline import JobManager
from app.server import MusicServer


def _read_response(sock: socket.socket) -> tuple[int, bytes, dict[str, str]]:
    data = b""
    while b"\r\n\r\n" not in data:
        chunk = sock.recv(4096)
        if not chunk:
            break
        data += chunk
    head, _, rest = data.partition(b"\r\n\r\n")
    status = int(head.split(b" ")[1])
    headers: dict[str, str] = {}
    length = 0
    for line in head.split(b"\r\n")[1:]:
        key, _, value = line.decode("latin-1").partition(":")
        headers[key.strip().lower()] = value.strip()
        if key.lower() == "content-length":
            length = int(value.strip())
    while len(rest) < length:
        rest += sock.recv(4096)
    return status, rest, headers


def _post(port: int, path: str, body: dict) -> tuple[int, bytes, dict[str, str]]:
    raw = json.dumps(body).encode("utf-8")
    head = (
        f"POST {path} HTTP/1.1\r\n"
        "Host: 127.0.0.1\r\n"
        "Content-Type: application/json\r\n"
        f"Content-Length: {len(raw)}\r\n"
        "Connection: keep-alive\r\n\r\n"
    ).encode("ascii")
    with socket.create_connection(("127.0.0.1", port), timeout=5) as sock:
        sock.sendall(head + raw)
        return _read_response(sock)


def test_api_post_closes_connection(store):
    server = MusicServer(Api(store, JobManager()), port=0)
    url = server.start()
    port = int(url.rsplit(":", 1)[-1].strip("/"))
    try:
        # This route deliberately ignores the body.
        first, _, headers = _post(port, "/api/jobs/missing/cancel", {})
        assert first == 200
        assert headers.get("x-musictool") == "1"
        assert headers.get("connection") == "close"

        # A fresh connection must still parse the request normally.
        second, body, _ = _post(port, "/api/jobs/missing/cancel", {})
        assert second == 200, body[:200]
        assert b"Unsupported method" not in body
    finally:
        server.stop()
