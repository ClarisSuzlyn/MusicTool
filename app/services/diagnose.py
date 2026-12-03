"""Diagnostics: compare stored classifications with a reference folder or corrections."""
from __future__ import annotations

from typing import Any

from ..store import Store
from .compare import entries_from_folder, normalize_artist, normalize_title

_LANGUAGE_FOLDERS = {
    "中文": "zh", "华语": "zh", "国语": "zh", "汉语": "zh", "粤语": "zh", "chinese": "zh", "zh": "zh",
    "日语": "ja", "日文": "ja", "japanese": "ja", "ja": "ja",
    "韩语": "ko", "韩文": "ko", "korean": "ko", "ko": "ko",
    "英语": "en", "英文": "en", "english": "en", "en": "en",
    "纯音乐": "instrumental", "伴奏": "instrumental", "instrumental": "instrumental",
    "其他": "other", "其他语种": "other", "other": "other",
}


def _folder_language(name: str) -> str:
    return _LANGUAGE_FOLDERS.get(name.strip().lower(), "") or _LANGUAGE_FOLDERS.get(name.strip(), "")


def diagnose(store: Store, reference_folder: str, limit: int = 500) -> dict[str, Any]:
    entries = entries_from_folder(reference_folder, language_from_parent=True)
    expected: dict[str, str] = {}
    for entry in entries:
        language = _folder_language(entry.get("language", ""))
        if not language:
            continue
        key = f"{normalize_artist(entry['artist'])}|{normalize_title(entry['title'])}"
        expected[key] = language
        expected[normalize_title(entry["title"])] = language
    if not expected:
        raise ValueError("参考文件夹里没有可识别的语种子目录（中文/日语/韩语/英语/纯音乐…）")

    rows, _total = store.list_tracks(limit=500000, sort="path")
    confusion: dict[str, dict[str, int]] = {}
    languages: dict[str, dict[str, int]] = {}
    mismatches: list[dict[str, Any]] = []
    checked = correct = 0
    for track in rows:
        if not track.get("analysis"):
            continue
        title = normalize_title(track.get("title") or "")
        artist = normalize_artist(track.get("artist") or "")
        want = expected.get(f"{artist}|{title}") or expected.get(title)
        if not want:
            continue
        got = (track.get("analysis") or {}).get("language") or track.get("language") or "unknown"
        checked += 1
        bucket = languages.setdefault(want, {"total": 0, "correct": 0})
        bucket["total"] += 1
        confusion.setdefault(want, {})
        confusion[want][got] = confusion[want].get(got, 0) + 1
        if got == want:
            bucket["correct"] += 1
            correct += 1
        else:
            mismatches.append({
                "id": track["id"],
                "title": track.get("title"),
                "artist": track.get("artist"),
                "path": track.get("path"),
                "expected": want,
                "actual": got,
                "confidence": round(float(track.get("confidence") or 0), 3),
                "corrected": track.get("corrected", False),
            })
    accuracy = round(correct / checked * 100, 2) if checked else 0.0
    return {
        "summary": {
            "references": len(entries),
            "checked": checked,
            "correct": correct,
            "accuracy": accuracy,
            "mismatches": len(mismatches),
        },
        "languages": {
            key: {**value, "accuracy": round(value["correct"] / value["total"] * 100, 2) if value["total"] else 0}
            for key, value in sorted(languages.items())
        },
        "confusion": confusion,
        "mismatches": mismatches[:limit],
        "truncated": len(mismatches) > limit,
    }


def diagnose_corrections(store: Store, limit: int = 500) -> dict[str, Any]:
    corrections = store.corrections()
    rows: list[dict[str, Any]] = []
    correct = 0
    for correction in corrections:
        track = store.get_track(correction["track_id"])
        if not track:
            continue
        analysis = store.get_analysis(correction["track_id"]) or {}
        got = analysis.get("language") or "unknown"
        want = correction["language"]
        ok = got == want
        correct += int(ok)
        rows.append({
            "id": track["id"],
            "title": track.get("title"),
            "artist": track.get("artist"),
            "expected": want,
            "actual": got,
            "confidence": round(float(track.get("confidence") or 0), 3),
            "ok": ok,
        })
    total = len(rows)
    return {
        "summary": {
            "checked": total,
            "correct": correct,
            "accuracy": round(correct / total * 100, 2) if total else 0.0,
        },
        "rows": rows[:limit],
        "truncated": total > limit,
    }
