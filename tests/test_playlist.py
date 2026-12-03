"""Playlist generation and export tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.library import track_id
from app.services import playlist


class FakeJob:
    def __init__(self):
        self.result = None
        self.logs = []

    def log(self, message, level="info"):
        self.logs.append((level, message))

    def progress(self, done, total=None, current="", message=""):
        pass


class FakeJobs:
    def start(self, kind, title, total, worker, **kwargs):
        job = FakeJob()
        job.result = worker(job)
        job.kind = kind
        job.title = title
        job.total = total
        return job


def _make_files(folder: Path, names):
    for name in names:
        (folder / name).write_bytes(b"")


def test_render_line_templates():
    entry = {"artist": "周杰伦", "title": "晴天", "album": "叶惠美", "filename": "晴天", "ext": "flac", "index": 1, "path": "x"}
    assert playlist.render_line(entry, "{artist} - {title}") == "周杰伦 - 晴天"
    assert playlist.render_line(entry, "{title} - {artist}") == "晴天 - 周杰伦"
    assert playlist.render_line(entry, "{index}. {title}", include_ext=True) == "1. 晴天.flac"
    # Empty artist must not leave a dangling separator.
    assert playlist.render_line({**entry, "artist": ""}, "{artist} - {title}") == "晴天"


def test_collect_sorts_and_dedupes(tmp_path):
    _make_files(tmp_path, ["B - Song.flac", "A - Song.flac", "A - Song.mp3"])
    result = playlist.collect(tmp_path, use_metadata=False, dedupe=True)
    assert result["total"] == 2
    assert result["duplicates"] == 1
    lines = [item["line"] for item in result["items"]]
    assert lines == ["A - Song", "B - Song"]


def test_collect_keeps_extension_when_asked(tmp_path):
    _make_files(tmp_path, ["Artist - Title.flac"])
    result = playlist.collect(tmp_path, use_metadata=False, include_ext=True)
    assert result["items"][0]["line"].endswith(".flac")


def test_export_txt_and_csv(tmp_path):
    _make_files(tmp_path, ["Artist - Title.flac"])
    txt = playlist.export(tmp_path, fmt="txt", use_metadata=False, output_path=tmp_path / "out.txt")
    assert Path(txt["path"]).suffix == ".txt"
    assert "Artist - Title" in Path(txt["path"]).read_text(encoding="utf-8-sig")
    csv_path = Path(playlist.export(tmp_path, fmt="csv", use_metadata=False, output_path=tmp_path / "out.csv")["path"])
    assert "歌名,歌手" in csv_path.read_text(encoding="utf-8-sig")


def test_export_rejects_unknown_format(tmp_path):
    with pytest.raises(ValueError):
        playlist.export(tmp_path, fmt="pdf")


def test_export_xlsx_and_docx(tmp_path):
    _make_files(tmp_path, ["Artist - Title.flac"])
    xlsx = Path(playlist.export(tmp_path, fmt="xlsx", use_metadata=False, output_path=tmp_path / "out.xlsx")["path"])
    docx = Path(playlist.export(tmp_path, fmt="docx", use_metadata=False, output_path=tmp_path / "out.docx")["path"])
    assert xlsx.stat().st_size > 0
    assert docx.stat().st_size > 0


def _seed(store, tmp_path):
    source = tmp_path / "music"
    source.mkdir(exist_ok=True)
    audio = source / "Artist - Title.flac"
    audio.write_bytes(b"audio")
    tid = track_id(audio)
    store.upsert_tracks([{
        "id": tid, "path": str(audio), "folder": str(source),
        "filename": audio.name, "ext": ".flac", "size": 5, "mtime": 0,
        "title": "Title", "artist": "Artist", "duration": 1.0,
    }])
    return tid


def test_copy_matches_plan(tmp_path, store):
    source = tmp_path / "music"
    source.mkdir()
    target = tmp_path / "picked"
    tid = _seed(store, tmp_path)
    job = playlist.copy_matches(store, FakeJobs(), [tid], target)
    assert job.result["copied"] == 1
    assert (target / "Artist - Title.flac").exists()


def test_copy_matches_avoids_overwrite(tmp_path, store):
    source = tmp_path / "music"
    source.mkdir()
    target = tmp_path / "picked"
    tid = _seed(store, tmp_path)
    playlist.copy_matches(store, FakeJobs(), [tid], target)
    again = playlist.copy_matches(store, FakeJobs(), [tid], target)
    assert again.result["copied"] == 1
    assert (target / "Artist - Title (2).flac").exists()


def test_render_line_supports_numbering(tmp_path):
    folder = tmp_path / 'music'
    folder.mkdir()
    (folder / 'A - B.flac').write_bytes(b'0')
    data = playlist.collect(str(folder), numbered=True, limit=10)
    assert data['numbered'] is True
    assert data['items'][0]['line'].startswith('1. ')

