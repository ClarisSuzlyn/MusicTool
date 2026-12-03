from __future__ import annotations

from app.models import Analysis
from app.services.organize import build_plan


def _track(store, track_id: str, path: str, language: str):
    store.upsert_tracks([{
        "id": track_id, "path": path, "folder": path.rsplit("\\", 1)[0],
        "filename": path.rsplit("\\", 1)[-1], "ext": ".wav", "size": 100,
        "mtime": 1.0, "title": "森林", "artist": "BGM", "duration": 3.0,
    }])
    store.save_analysis(Analysis(track_id=track_id, language=language, confidence=0.9, instrumental=(language == "instrumental"), score=0.1))


def test_plan_does_not_double_extension(store, settings):
    settings["library"]["paths"] = [r"C:\music"]
    _track(store, "a", r"C:\music\BGM - 森林.wav", "instrumental")
    plan = build_plan(
        store, settings,
        scope="all", ids=[], only_analyzed=True, include_unknown=False,
        action="copy", layout="language", split_limit=None,
        template="{artist} - {title}", target_root=r"C:\out",
    )
    destination = plan["items"][0]["destination"]
    assert destination.endswith(r"BGM - 森林.wav")
    assert "..wav" not in destination


def test_plan_skips_unknown(store, settings):
    settings["library"]["paths"] = [r"C:\music"]
    _track(store, "b", r"C:\music\b.wav", "unknown")
    plan = build_plan(
        store, settings,
        scope="all", ids=[], only_analyzed=True, include_unknown=False,
        action="copy", layout="flat", split_limit=None,
        template="{title}", target_root=r"C:\out",
    )
    assert plan["items"] == []
    assert plan["summary"]["skipped"] == 1
