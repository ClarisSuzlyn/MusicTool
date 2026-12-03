"""Compare the library against a reference playlist / folder."""
from __future__ import annotations

import os
import re
import unicodedata
from pathlib import Path
from typing import Any, Iterable

from ..config import SUPPORTED_EXTENSIONS
from ..library import parse_filename

_BRACKETS = re.compile(r"[\(（\[【].*?[\)）\]】]")
_FEAT = re.compile(r"\b(feat|ft|featuring|prod)\b\.?\s*.*$", re.IGNORECASE)
_PUNCT = re.compile(r"[^\w\u4e00-\u9fff]+", re.UNICODE)


def normalize_title(text: str) -> str:
    value = unicodedata.normalize("NFKC", text or "").lower()
    value = _BRACKETS.sub(" ", value)
    value = _FEAT.sub(" ", value)
    value = _PUNCT.sub(" ", value)
    return re.sub(r"\s+", " ", value).strip()


def normalize_artist(text: str) -> str:
    value = unicodedata.normalize("NFKC", text or "").lower()
    value = re.split(r"[&,，、/;；]|\bfeat\b|\bft\b", value)[0]
    value = _PUNCT.sub(" ", value)
    return re.sub(r"\s+", " ", value).strip()


def _walk_audio(folder: str) -> list[Path]:
    root = Path(folder).expanduser()
    if not root.is_dir():
        return []
    found: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not d.startswith((".", "$", "~"))]
        for name in filenames:
            path = Path(dirpath) / name
            if path.suffix.lower() in SUPPORTED_EXTENSIONS:
                found.append(path)
    return found


def entries_from_folder(folder: str, language_from_parent: bool = False) -> list[dict[str, Any]]:
    entries = []
    root = Path(folder).expanduser()
    for path in _walk_audio(folder):
        parsed = parse_filename(path.name, path.parent.name if language_from_parent else "")
        title = parsed["title"] or path.stem
        artist = parsed["artist"]
        language = ""
        if language_from_parent:
            try:
                relative = path.relative_to(root)
                language = relative.parts[0] if len(relative.parts) > 1 else ""
            except Exception:
                language = ""
        entries.append({
            "raw": path.name,
            "title": title,
            "artist": artist,
            "language": language,
            "path": str(path),
        })
    return entries


def entries_from_text(text: str) -> list[dict[str, Any]]:
    entries = []
    for line in (text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        parsed = parse_filename(line, "")
        entries.append({"raw": line, "title": parsed["title"] or line, "artist": parsed["artist"], "language": "", "path": ""})
    return entries


def _best_match(track: dict[str, Any], references: list[dict[str, Any]], used: set[int]) -> tuple[int, float, str]:
    title = normalize_title(track.get("title") or track.get("filename") or "")
    artist = normalize_artist(track.get("artist") or "")
    best = (-1, 0.0, "")
    for index, ref in enumerate(references):
        if index in used:
            continue
        ref_title = normalize_title(ref["title"])
        if not title or not ref_title:
            continue
        ref_artist = normalize_artist(ref["artist"])
        score, level = 0.0, ""
        if title == ref_title:
            if artist and ref_artist and artist == ref_artist:
                score, level = 0.99, "标题+歌手"
            else:
                score, level = 0.90, "标题"
        elif title == ref_artist and artist and artist == ref_title:
            # "标题 - 歌手" vs "歌手 - 标题": the two sides were typed in the
            # opposite order, which is extremely common in copied playlists.
            score, level = 0.86, "标题+歌手（顺序相反）"
        elif title and ref_title and (title in ref_title or ref_title in title):
            score, level = 0.74, "标题包含"
        if score > best[1]:
            best = (index, score, level)
    return best


def compare_lists(
    left: list[dict[str, Any]],
    right: list[dict[str, Any]],
    limit: int = 2000,
) -> dict[str, Any]:
    """Match two independent playlists (A vs B), not the library."""
    used: set[int] = set()
    matched: list[dict[str, Any]] = []
    only_left: list[dict[str, Any]] = []
    for entry in left:
        index, score, level = _best_match(entry, right, used)
        if index >= 0:
            used.add(index)
            matched.append({
                "left": entry.get("raw") or entry.get("title"),
                "right": right[index].get("raw") or right[index].get("title"),
                "left_title": entry.get("title") or "",
                "left_artist": entry.get("artist") or "",
                "right_title": right[index].get("title") or "",
                "right_artist": right[index].get("artist") or "",
                "score": round(score, 2),
                "level": level,
            })
        else:
            only_left.append({
                "raw": entry.get("raw") or entry.get("title"),
                "title": entry.get("title") or "",
                "artist": entry.get("artist") or "",
            })
    only_right = [
        {"raw": entry.get("raw") or entry.get("title"), "title": entry.get("title") or "", "artist": entry.get("artist") or ""}
        for index, entry in enumerate(right) if index not in used
    ]
    total = len(left) + len(right)
    return {
        "summary": {
            "left": len(left),
            "right": len(right),
            "matched": len(matched),
            "only_left": len(only_left),
            "only_right": len(only_right),
            "match_rate": round(len(matched) / max(1, total) * 200, 2),
        },
        "matched": matched[:limit],
        "only_left": only_left[:limit],
        "only_right": only_right[:limit],
        "truncated": any(len(items) > limit for items in (matched, only_left, only_right)),
    }


def compare(
    tracks: Iterable[dict[str, Any]],
    references: list[dict[str, Any]],
    limit: int = 2000,
) -> dict[str, Any]:
    references = list(references)
    used: set[int] = set()
    matched: list[dict[str, Any]] = []
    unmatched: list[dict[str, Any]] = []
    for track in tracks:
        index, score, level = _best_match(track, references, used)
        brief = {
            "id": track.get("id"),
            "title": track.get("title") or track.get("filename"),
            "artist": track.get("artist") or "",
            "path": track.get("path") or "",
        }
        if index >= 0:
            used.add(index)
            matched.append({**brief, "ref": references[index]["raw"], "ref_language": references[index].get("language", ""), "score": round(score, 2), "level": level})
        else:
            unmatched.append(brief)
    unused = [ref for index, ref in enumerate(references) if index not in used]
    return {
        "summary": {
            "tracks": len(matched) + len(unmatched),
            "matched": len(matched),
            "unmatched": len(unmatched),
            "references": len(references),
            "unused_references": len(unused),
            "match_rate": round(len(matched) / max(1, len(matched) + len(unmatched)) * 100, 2),
        },
        "matched": matched[:limit],
        "unmatched": unmatched[:limit],
        "unused": [
            {"raw": ref["raw"], "title": ref["title"], "language": ref.get("language", "")}
            for ref in unused[:limit]
        ],
        "truncated": any(len(items) > limit for items in (matched, unmatched, unused)),
    }
