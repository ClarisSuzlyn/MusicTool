"""Extension matching must not depend on whether settings store the dot."""
from __future__ import annotations

from pathlib import Path

from app.library import iter_audio_files


def _settings(exts: list[str]) -> dict:
    return {"library": {"extensions": exts, "recursive": True, "exclude_dirs": []}}


def test_extensions_without_dot_are_matched(tmp_path: Path) -> None:
    (tmp_path / "song.MP3").write_bytes(b"x")
    (tmp_path / "cover.jpg").write_bytes(b"x")
    files, errors = iter_audio_files([str(tmp_path)], _settings(["mp3", "flac"]))
    assert errors == []
    assert [Path(item).name for item in files] == ["song.MP3"]


def test_extensions_with_dot_are_matched(tmp_path: Path) -> None:
    (tmp_path / "song.flac").write_bytes(b"x")
    files, errors = iter_audio_files([str(tmp_path)], _settings([".flac"]))
    assert errors == []
    assert [Path(item).name for item in files] == ["song.flac"]
