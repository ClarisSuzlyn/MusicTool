from pathlib import Path

import pytest

from app.config import DEFAULT_SETTINGS
from app.services import toolbox


def test_scan_encrypted_counts(tmp_path: Path):
    (tmp_path / "a.kgg").write_bytes(b"x")
    (tmp_path / "b.kgma").write_bytes(b"x")
    (tmp_path / "c.flac").write_bytes(b"x")
    nested = tmp_path / "sub"
    nested.mkdir()
    (nested / "d.ncm").write_bytes(b"x")

    result = toolbox.scan_encrypted(str(tmp_path))

    assert result["total"] == 3
    assert result["by_ext"] == {".kgg": 1, ".kgma": 1, ".ncm": 1}
    assert {item["name"] for item in result["items"]} == {"a.kgg", "b.kgma", "d.ncm"}


def test_list_tools_detects_bundled_binaries(tmp_path: Path, monkeypatch):
    conv = tmp_path / "kugo-converter"
    conv.mkdir()
    (conv / "Kugo-Music-Converter-v0.6.1-windows-amd64.exe").write_bytes(b"x")
    exp = tmp_path / "kugou-exporter"
    exp.mkdir()
    (exp / "kugou-exporter-win-v1.1.1.exe").write_bytes(b"x")
    monkeypatch.setattr(toolbox, "TOOLS_DIR", tmp_path)
    monkeypatch.setattr(toolbox, "user_tools_dir", lambda: tmp_path)

    data = toolbox.list_tools(DEFAULT_SETTINGS)
    by_key = {item["key"]: item for item in data["items"]}

    assert by_key["kugo_converter"]["installed"] is True
    assert by_key["kugo_converter"]["version"] == "v0.6.1"
    assert by_key["kugou_exporter"]["installed"] is True
    assert by_key["gomusic"]["kind"] == "link"
    assert ".kgg" in data["encrypted_extensions"]


def test_launch_unknown_tool_raises():
    with pytest.raises(KeyError):
        toolbox.launch_tool(DEFAULT_SETTINGS, "nope")

def test_download_tool_streams_to_subdir(tmp_path: Path, monkeypatch):
    payload = b"fake-binary"
    fake_tool = {
        "key": "fake_tool",
        "name": "Fake",
        "label": "Fake Tool",
        "repo": "https://example.invalid",
        "license": "MIT",
        "pinned": "v1",
        "latest": "v1",
        "kind": "gui",
        "description": "",
        "notes": "",
        "formats": [],
        "subdir": "fake",
        "pattern": r".*\.exe$",
        "download_url": "https://example.invalid/fake.exe",
        "asset_name": "fake.exe",
        "expected_size": len(payload),
    }

    class Response:
        headers = {"Content-Length": str(len(payload))}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, _size):
            nonlocal payload
            chunk, payload = payload, b""
            return chunk

    monkeypatch.setattr(toolbox, "TOOL_DEFS", [fake_tool])
    monkeypatch.setattr(toolbox, "TOOLS_DIR", tmp_path)
    monkeypatch.setattr(toolbox, "user_tools_dir", lambda: tmp_path)
    monkeypatch.setattr(toolbox, "urlopen", lambda *a, **k: Response())

    result = toolbox.download_tool(DEFAULT_SETTINGS, "fake_tool")

    assert Path(result["path"]) == tmp_path / "fake" / "fake.exe"
    assert Path(result["path"]).read_bytes() == b"fake-binary"

