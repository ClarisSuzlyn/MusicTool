"""Library scanning, metadata, filename parsing and cover extraction."""
from __future__ import annotations

import hashlib
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Callable

from .config import covers_dir
from .media import _no_window  # noqa: F401  (kept for symmetry / future use)

_QUALITY_TAGS = re.compile(
    r"[\[\(【（]\s*(?:flac|wav|ape|mp3|aac|m4a|320k|256k|192k|128k|hires|hi-?res|"
    r"dsd|dsf|24bit|16bit|无损|高品质|高音质|mqms\d*|sq|hq|ost)\s*[\]\)】）]",
    re.IGNORECASE,
)
_TRACK_PREFIX = re.compile(r"^\s*(?:\d{1,3}|[A-Da-d]\d{1,2})[\s._\-、]+")
_SPLIT = re.compile(r"\s+[-–—－]\s+")
_SPACES = re.compile(r"\s+")
_BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def clean_filename(filename: str) -> str:
    stem = filename
    for ext in (".flac", ".mp3", ".wav", ".ape", ".ogg", ".m4a", ".aac", ".wma", ".opus"):
        if stem.lower().endswith(ext):
            stem = stem[: -len(ext)]
            break
    stem = stem.replace("_", " ")
    stem = _QUALITY_TAGS.sub(" ", stem)
    stem = _TRACK_PREFIX.sub("", stem)
    stem = _SPACES.sub(" ", stem).strip(" .-_")
    return stem.strip()


def parse_filename(filename: str, folder_name: str = "") -> dict[str, str]:
    """Heuristic parse of ``Artist - Title`` style filenames (fallback only)."""
    base = clean_filename(filename)
    title, artist = base, ""
    parts = _SPLIT.split(base)
    if len(parts) >= 2:
        left, right = parts[0].strip(), " - ".join(parts[1:]).strip()
        left = _TRACK_PREFIX.sub("", left).strip()
        # If the folder looks like the artist, prefer the standard Artist - Title.
        folder = folder_name.strip()
        if folder and (folder.lower() in left.lower() or left.lower() in folder.lower()):
            artist, title = left, right
        elif folder and (folder.lower() in right.lower()):
            title, artist = left, right
        else:
            artist, title = left, right
    return {"title": title.strip(), "artist": artist.strip()}


def _first(value: Any) -> str:
    if isinstance(value, (list, tuple)):
        return str(value[0]) if value else ""
    return str(value) if value is not None else ""


def _looks_broken(text: str) -> bool:
    """Detect tags that were decoded with the wrong codepage.

    A damaged tag is worse than no tag: the filename is usually intact, so
    treating the garbage as empty lets ``parse_filename`` take over.
    """
    if not text:
        return False
    if "\ufffd" in text:
        return True
    if any(ord(ch) < 32 for ch in text):
        return True
    # UTF-8 read as Latin-1 leaves runs like "æ™´å¤©"; such text is dominated
    # by accented/rare letters rather than CJK.
    suspicious = sum(
        1 for ch in text
        if ch in "ÃÂÄÅÆÇÈÉÊËÌÍÎÏÐÑÒÓÔÕÖØÙÚÛÜÝÞßãäåæçèéêëìíîïðñòóôõöøùúûüýþÿ"
    )
    return suspicious >= 2 and suspicious / len(text) > 0.12


def read_metadata(path: str) -> dict[str, Any]:
    info: dict[str, Any] = {
        "title": "", "artist": "", "album": "", "duration": 0.0,
        "bitrate": 0, "sample_rate": 0, "channels": 0, "has_cover": False,
    }
    try:
        import mutagen
        audio = mutagen.File(path, easy=True)
    except Exception:
        audio = None
    if audio is None:
        return info
    tags = audio.tags or {}
    try:
        info["title"] = _first(tags.get("title")).strip()
        info["artist"] = (_first(tags.get("artist")) or _first(tags.get("albumartist"))).strip()
        info["album"] = _first(tags.get("album")).strip()
        for key in ("title", "artist", "album"):
            if _looks_broken(info[key]):
                info[key] = ""
    except Exception:
        pass
    stream = getattr(audio, "info", None)
    if stream is not None:
        info["duration"] = float(getattr(stream, "length", 0) or 0)
        info["bitrate"] = int(getattr(stream, "bitrate", 0) or 0)
        info["sample_rate"] = int(getattr(stream, "sample_rate", 0) or 0)
        info["channels"] = int(getattr(stream, "channels", 0) or 0)
    info["has_cover"] = has_embedded_cover(path)
    return info


def has_embedded_cover(path: str) -> bool:
    try:
        import mutagen
        audio = mutagen.File(path)
        if audio is None:
            return False
        pictures = getattr(audio, "pictures", None)
        if pictures:
            return True
        tags = getattr(audio, "tags", None)
        if tags is None:
            return False
        if hasattr(tags, "getall"):
            return bool(tags.getall("APIC"))
        if "covr" in tags:
            return bool(tags.get("covr"))
        if "metadata_block_picture" in tags:
            return bool(tags.get("metadata_block_picture"))
    except Exception:
        return False
    return False


def read_cover(path: str) -> tuple[bytes, str] | None:
    """Return ``(image_bytes, mime)`` for the first embedded picture."""
    try:
        import mutagen
        audio = mutagen.File(path)
        if audio is None:
            return None
        pictures = getattr(audio, "pictures", None)
        if pictures:
            pic = pictures[0]
            return bytes(pic.data), pic.mime or _guess_mime(bytes(pic.data))
        tags = getattr(audio, "tags", None)
        if tags is None:
            return None
        if hasattr(tags, "getall"):
            apics = tags.getall("APIC")
            if apics:
                return bytes(apics[0].data), apics[0].mime or "image/jpeg"
        if "covr" in tags and tags.get("covr"):
            data = bytes(tags.get("covr")[0])
            return data, _guess_mime(data)
        blocks = tags.get("metadata_block_picture") if hasattr(tags, "get") else None
        if blocks:
            import base64
            from mutagen.flac import Picture
            block = blocks[0] if isinstance(blocks, (list, tuple)) else blocks
            raw = base64.b64decode(block)
            pic = Picture(raw)
            return bytes(pic.data), pic.mime or _guess_mime(bytes(pic.data))
    except Exception:
        return None
    return None


def _guess_mime(data: bytes) -> str:
    if data.startswith(b"\x89PNG"):
        return "image/png"
    if data.startswith(b"GIF8"):
        return "image/gif"
    if data.startswith(b"RIFF"):
        return "image/webp"
    return "image/jpeg"


def cached_cover(track_id: str, path: str) -> tuple[Path, str] | None:
    ext = ".img"
    cache = covers_dir() / f"{track_id}{ext}"
    mime_file = covers_dir() / f"{track_id}.mime"
    if cache.exists() and cache.stat().st_size > 0:
        mime = mime_file.read_text(encoding="ascii") if mime_file.exists() else "image/jpeg"
        return cache, mime
    found = read_cover(path)
    if not found:
        return None
    data, mime = found
    try:
        cache.write_bytes(data)
        mime_file.write_text(mime, encoding="ascii")
    except Exception:
        return None
    return cache, mime


def track_id(path: str) -> str:
    norm = os.path.normcase(os.path.abspath(path))
    return hashlib.sha1(norm.encode("utf-8", "surrogatepass")).hexdigest()[:16]


def iter_audio_files(roots: list[str], settings: dict) -> tuple[list[str], list[str]]:
    raw_exts = settings.get("library", {}).get("extensions", [])
    # Settings are stored without the leading dot (mp3, flac, ...), while
    # path suffixes always start with one. Normalise both sides so a custom
    # extension list can never silently scan zero files.
    exts = {"." + str(e).lower().lstrip(".") for e in raw_exts if str(e).strip()}
    if not exts:
        exts = {".mp3", ".flac", ".wav", ".m4a", ".ogg", ".ape"}
    exclude = set(settings.get("library", {}).get("exclude_dirs", []))
    recursive = bool(settings.get("library", {}).get("recursive", True))
    files: list[str] = []
    errors: list[str] = []
    for raw in roots:
        root = Path(raw)
        if not root.exists():
            errors.append(f"目录不存在：{root}")
            continue
        if root.is_file():
            if root.suffix.lower() in exts:
                files.append(str(root))
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [
                d for d in dirnames
                if d not in exclude and not d.startswith(".") and not d.startswith("$")
            ]
            for name in filenames:
                if name.startswith("."):
                    continue
                if Path(name).suffix.lower() in exts:
                    files.append(os.path.join(dirpath, name))
            if not recursive:
                break
    return files, errors


def scan(
    store,
    settings: dict,
    paths: list[str] | None = None,
    on_progress: Callable[[int, int, str], None] | None = None,
    cancel=None,
) -> dict[str, Any]:
    """Scan folders into the store. Returns a report dict."""
    roots = [str(Path(p)) for p in (paths if paths is not None else settings["library"].get("paths", []))]
    roots = [r for r in roots if r]
    if not roots:
        return {"total": 0, "added": 0, "updated": 0, "unchanged": 0,
                "errors": ["未配置音乐文件夹"], "elapsed": 0, "cancelled": False}

    started = time.time()
    files, errors = iter_audio_files(roots, settings)
    existing = store.existing_map()
    seen: list[str] = []
    added = updated = unchanged = 0
    processed = 0
    folders = {path: Path(path).parent.name for path in files}
    total = len(files)

    def build(path: str) -> dict[str, Any] | None:
        st = os.stat(path)
        cached = existing.get(path)
        if cached and int(cached["size"]) == st.st_size and abs(float(cached["mtime"]) - st.st_mtime) < 0.001:
            return {"__unchanged": True, "path": path}
        meta = read_metadata(path)
        parsed = parse_filename(Path(path).name, folders.get(path, ""))
        ext = Path(path).suffix.lower()
        title = meta["title"] or parsed["title"] or clean_filename(Path(path).name) or Path(path).stem
        artist = meta["artist"] or parsed["artist"]
        return {
            "id": track_id(path),
            "path": path,
            "folder": str(Path(path).parent),
            "filename": Path(path).name,
            "ext": ext,
            "size": st.st_size,
            "mtime": st.st_mtime,
            "title": title.strip(),
            "artist": artist.strip(),
            "album": meta["album"].strip(),
            "duration": round(float(meta["duration"]), 3),
            "bitrate": int(meta["bitrate"] or 0),
            "sample_rate": int(meta["sample_rate"] or 0),
            "channels": int(meta["channels"] or 0),
            "has_cover": bool(meta["has_cover"]),
            "missing": 0,
        }

    workers = max(2, min(8, (os.cpu_count() or 4)))
    batch: list[dict[str, Any]] = []
    cancelled = False
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(build, path): path for path in files}
        for future in as_completed(futures):
            if cancel is not None and cancel.is_set():
                cancelled = True
                for pending in futures:
                    pending.cancel()
                break
            path = futures[future]
            processed += 1
            try:
                item = future.result()
            except Exception as exc:  # unreadable / removed file
                if len(errors) < 50:
                    errors.append(f"{path}: {exc}")
                item = None
            if item is not None:
                seen.append(path)
                if item.get("__unchanged"):
                    unchanged += 1
                else:
                    if path in existing:
                        updated += 1
                    else:
                        added += 1
                    batch.append(item)
            if len(batch) >= 40:
                store.upsert_tracks(batch)
                batch.clear()
            if on_progress and (processed % 5 == 0 or processed == total):
                on_progress(processed, total, path)
    if batch:
        store.upsert_tracks(batch)
    if on_progress:
        on_progress(processed, total, "")
    if not cancelled:
        store.finalize_scan(roots, seen)
    return {
        "total": total,
        "added": added,
        "updated": updated,
        "unchanged": unchanged,
        "processed": processed,
        "errors": errors[:50],
        "elapsed": round(time.time() - started, 2),
        "cancelled": cancelled,
        "roots": roots,
    }


def sanitize_filename(name: str, fallback: str = "未知曲目") -> str:
    cleaned = _BAD_CHARS.sub("", name).strip(" .")
    cleaned = _SPACES.sub(" ", cleaned)
    return (cleaned or fallback)[:180]


def safe_component(name: str, fallback: str = "未知") -> str:
    cleaned = _BAD_CHARS.sub("", name).strip(" .")
    cleaned = _SPACES.sub(" ", cleaned)
    return (cleaned or fallback)[:80]
