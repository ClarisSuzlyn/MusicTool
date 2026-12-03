from __future__ import annotations

from app.classify.scoring import aggregate, decide


def win(language="", confidence=0.0, energy=0.02, text="", no_speech=1.0):
    return {"language": language, "confidence": confidence, "energy": energy, "text": text, "no_speech": no_speech}


def test_instrumental_when_no_speech(settings):
    windows = [win(no_speech=0.95, text="") for _ in range(5)]
    result = aggregate(windows, settings)
    assert result["votes"] == {}
    verdict = decide(windows, 180, settings, "standard")
    assert verdict["instrumental"] is True
    assert verdict["language"] == "instrumental"
    assert verdict["confidence"] >= settings["classify"]["thresholds"]["instrumental"]


def test_language_when_speech(settings):
    windows = [win("zh", 0.92, 0.05, "晴天 故事的小黄花", 0.03) for _ in range(4)]
    verdict = decide(windows, 200, settings, "standard")
    assert verdict["instrumental"] is False
    assert verdict["language"] == "zh"
    assert verdict["confidence"] > 0.6


def test_blacklist_dropped(settings):
    settings["classify"]["thresholds"]["blacklist_trust"] = 0.9
    windows = [win("km", 0.6, 0.05, "សួស្តី", 0.02) for _ in range(4)]
    result = aggregate(windows, settings)
    assert result["votes"] == {}


def test_no_evidence_is_not_instrumental(settings):
    windows = [win("unknown", 0.0, 0.02, "", None) for _ in range(4)]
    result = aggregate(windows, settings)
    assert result["instrumental_score"] <= 0.45
    verdict = decide(windows, 180, settings, "standard")
    assert verdict["language"] == "unknown"
    assert verdict["instrumental"] is False
