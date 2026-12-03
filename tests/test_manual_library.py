from __future__ import annotations

from app.models import Analysis
from app.classify.pipeline import ClassifyPipeline, Job, JobManager


def track(track_id: str, path: str, **extra) -> dict:
    data = {
        "id": track_id, "path": path,
        "folder": str(path).rsplit("\\", 1)[0],
        "filename": str(path).rsplit("\\", 1)[-1],
        "ext": ".flac", "size": 1024, "mtime": 1.0,
        "title": "晴天", "artist": "周杰伦", "album": "",
        "duration": 100.0, "bitrate": 900000, "sample_rate": 44100,
        "channels": 2, "has_cover": False,
    }
    data.update(extra)
    return data


def test_manual_rule_is_normalized_and_upserted(store):
    rule = store.save_manual_rule("周杰伦", "晴天", "zh", False, "原唱")
    assert store.find_manual_rule(" 周杰伦 ", "晴天")["language"] == "zh"
    assert store.find_manual_rule("周杰伦", "晴天")["id"] == rule["id"]

    updated = store.save_manual_rule("周杰伦", "晴天", "instrumental", True, "其实是伴奏")
    assert updated["id"] == rule["id"]
    found = store.find_manual_rule("周杰伦", "晴天")
    assert found["language"] == "instrumental"
    assert found["instrumental"] == 1
    assert store.manual_count() == 1


def test_manual_library_survives_clear_library(store):
    store.upsert_tracks([track("a", r"C:\m\a.flac")])
    store.save_analysis(Analysis(track_id="a", language="zh", confidence=0.8, score=0.2))
    store.save_manual_rule("周杰伦", "晴天", "zh", note="人工确认")
    store.clear_library()
    assert store.stats()["total"] == 0
    assert store.find_manual_rule("周杰伦", "晴天") is not None
    assert store.manual_count() == 1


def test_manual_library_search_and_clear(store):
    store.save_manual_rule("A", "One", "en")
    store.save_manual_rule("B", "Two", "ja", note="动画")
    rows, total = store.manual_rules(query="动画")
    assert total == 1 and rows[0]["title"] == "Two"
    rows, total = store.manual_rules()
    assert total == 2 and len(rows) == 2
    store.delete_manual_rule(rows[0]["id"])
    assert store.manual_count() == 1
    store.clear_manual_library()
    assert store.manual_count() == 0


def test_apply_manual_library_writes_corrections(store):
    from app.api import Api
    from app.classify.pipeline import JobManager

    store.upsert_tracks([track("a", r"C:\m\a.flac")])
    store.upsert_tracks([track("b", r"C:\m\b.flac", title="七里香")])
    store.save_manual_rule("周杰伦", "晴天", "zh", note="原唱")
    result = Api(store, JobManager()).apply_manual_library()
    assert result["matched"] == 1 and result["updated"] == 1
    matched = store.get_track("a")
    assert matched["corrected"] is True
    assert matched["language"] == "zh" and matched["source"] == "manual"
    assert matched["correction_note"].startswith("人工分类库")


def test_pipeline_uses_manual_rule_without_audio(store, settings):
    store.save_manual_rule("周杰伦", "晴天", "zh", note="原唱")
    pipeline = ClassifyPipeline(store, JobManager())
    job = Job(id="x", kind="classify", title="t", total=1)
    result = pipeline._classify_track(
        {"id": "a", "path": r"C:\m\a.flac", "title": "晴天", "artist": "周杰伦", "filename": "a.flac"},
        settings, "standard", None, job,
    )
    language, confidence, instrumental, score, reasons, source, windows, elapsed, engine = result
    assert language == "zh" and confidence == 1.0
    assert instrumental is False and source == "manual-library"
    assert engine is None and windows == [] and "原唱" in reasons[0]
