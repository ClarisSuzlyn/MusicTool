from __future__ import annotations

from app.models import Analysis


def track(track_id: str, path: str, **extra) -> dict:
    data = {
        "id": track_id,
        "path": path,
        "folder": str(path).rsplit("\\", 1)[0],
        "filename": str(path).rsplit("\\", 1)[-1],
        "ext": ".flac",
        "size": 1024,
        "mtime": 1.0,
        "title": "歌",
        "artist": "人",
        "album": "",
        "duration": 100.0,
        "bitrate": 900000,
        "sample_rate": 44100,
        "channels": 2,
        "has_cover": False,
    }
    data.update(extra)
    return data


def test_upsert_and_analysis(store):
    assert store.upsert_tracks([track("a", r"C:\m\a.flac")]) == 1
    store.save_analysis(Analysis(track_id="a", language="zh", confidence=0.8, instrumental=False, score=0.2))
    rows, total = store.list_tracks(limit=10)
    assert total == 1
    assert rows[0]["language"] == "zh"
    assert store.stats()["by_language"]["zh"] == 1


def test_manual_correction_overrides(store):
    store.upsert_tracks([track("b", r"C:\m\b.flac")])
    store.save_analysis(Analysis(track_id="b", language="zh", confidence=0.9, instrumental=False, score=0.1))
    store.save_correction("b", "ko", "听感")
    rows, _ = store.list_tracks(limit=10)
    assert rows[0]["language"] == "ko"
    assert rows[0]["source"] == "manual"
    assert rows[0]["corrected"] is True
    store.clear_correction("b")
    rows, _ = store.list_tracks(limit=10)
    assert rows[0]["language"] == "zh"


def test_finalize_scan_marks_missing(store):
    store.upsert_tracks([track("c", r"C:\m\c.flac"), track("d", r"C:\m\d.flac")])
    store.finalize_scan([r"C:\m"], {r"C:\m\c.flac"})
    rows, _ = store.list_tracks(limit=10, include_missing=True)
    missing = {row["id"]: row["missing"] for row in rows}
    assert missing["c"] == 0
    assert missing["d"] == 1


def test_confidence_filters(store):
    store.upsert_tracks([track("e", r"C:\m\e.flac")])
    store.save_analysis(Analysis(track_id="e", language="en", confidence=0.4, instrumental=False, score=0.3))
    rows, total = store.list_tracks(language="lowconf", limit=10)
    assert total == 1
    store.save_correction("e", "en")
    rows, total = store.list_tracks(language="lowconf", limit=10)
    assert total == 0
    rows, total = store.list_tracks(language="corrected", limit=10)
    assert total == 1
