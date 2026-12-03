"""Audio transcoding through the bundled ffmpeg."""
from __future__ import annotations

import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from ..config import SUPPORTED_EXTENSIONS, app_home
from ..media import find_ffmpeg, ensure_ffmpeg_on_path
from ..store import Store
from ..classify.pipeline import Job, JobManager
from ..library import parse_filename, read_metadata, track_id

FORMATS: dict[str, dict[str, Any]] = {
    "mp3": {"label": "MP3", "ext": "mp3", "lossless": False, "args": lambda b: ["-c:a", "libmp3lame", "-b:a", f"{b}k", "-id3v2_version", "3"]},
    "flac": {"label": "FLAC 无损", "ext": "flac", "lossless": True, "args": lambda b: ["-c:a", "flac", "-compression_level", "5"]},
    "wav": {"label": "WAV 无损", "ext": "wav", "lossless": True, "args": lambda b: ["-c:a", "pcm_s16le"]},
    "m4a": {"label": "AAC / M4A", "ext": "m4a", "lossless": False, "args": lambda b: ["-c:a", "aac", "-b:a", f"{b}k", "-movflags", "+faststart"]},
    "opus": {"label": "Opus", "ext": "opus", "lossless": False, "args": lambda b: ["-c:a", "libopus", "-b:a", f"{b}k"]},
    "ogg": {"label": "OGG Vorbis", "ext": "ogg", "lossless": False, "args": lambda b: ["-c:a", "libvorbis", "-q:a", "6"]},
}

BITRATES = [128, 192, 256, 320]


def _relative_folder(folder: str, roots: list[str]) -> Path:
    """Return the folder relative to the first matching library root."""
    path = Path(folder)
    for root in roots:
        try:
            return path.relative_to(Path(root))
        except (ValueError, OSError):
            continue
    return Path(path.name) if path.name else Path()


def collect_folder(folder: str, recursive: bool = True, limit: int | None = None) -> list[dict[str, Any]]:
    """Build DB-shaped track dicts from any folder, without registering it."""
    root = Path(folder).expanduser()
    if not root.is_dir():
        raise FileNotFoundError(f"文件夹不存在：{folder}")
    walker = root.rglob("*") if recursive else root.iterdir()
    rows: list[dict[str, Any]] = []
    for path in walker:
        if not path.is_file() or path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue
        try:
            meta = read_metadata(path)
        except Exception:  # noqa: BLE001 - unreadable tags should not stop the scan
            meta = {}
        parsed = parse_filename(path.name, path.parent.name)
        rows.append({
            "id": f"local:{track_id(path)}",
            "path": str(path),
            "folder": str(path.parent),
            "filename": path.name,
            "ext": path.suffix,
            "size": path.stat().st_size,
            "mtime": path.stat().st_mtime,
            "title": meta.get("title") or parsed.get("title") or path.stem,
            "artist": meta.get("artist") or parsed.get("artist") or "",
            "album": meta.get("album") or "",
            "duration": float(meta.get("duration") or 0),
            "bitrate": int(meta.get("bitrate") or 0),
            "sample_rate": int(meta.get("sample_rate") or 0),
            "channels": int(meta.get("channels") or 0),
            "has_cover": False,
            "added_at": 0,
            "updated_at": 0,
            "missing": False,
        })
        if limit and len(rows) >= limit:
            break
    rows.sort(key=lambda item: item["path"].lower())
    return rows


def plan(
    store: Store,
    ids: list[str],
    target_format: str = "mp3",
    bitrate: int = 320,
    output_dir: str | None = None,
    keep_structure: bool = True,
    roots: list[str] | None = None,
    folder: str | None = None,
    recursive: bool = True,
) -> dict[str, Any]:
    if target_format not in FORMATS:
        raise ValueError(f"不支持的格式：{target_format}")
    fmt = FORMATS[target_format]
    root = Path(output_dir).expanduser() if output_dir else app_home() / "converted"
    if folder:
        tracks = collect_folder(folder, recursive=bool(recursive))
        roots = [str(Path(folder).expanduser())]
    else:
        tracks = store.get_tracks_by_ids(ids) if ids else []
    items = []
    for track in tracks:
        source = Path(track["path"])
        relative = _relative_folder(track.get("folder") or "", roots or [])
        parts = [fmt["label"]]
        if keep_structure and relative.parts:
            parts.extend(relative.parts)
        destination = root.joinpath(*parts, f"{source.stem}.{fmt['ext']}")
        items.append({
            "id": track["id"],
            "source": str(source),
            "destination": str(destination),
            "title": track.get("title") or source.stem,
            "artist": track.get("artist") or "",
            "size": int(track.get("size") or 0),
        })
    return {
        "format": target_format,
        "format_label": fmt["label"],
        "bitrate": bitrate,
        "root": str(root),
        "items": items,
        "summary": {"tracks": len(items), "bytes": sum(item["size"] for item in items)},
    }


def start(
    store: Store,
    jobs: JobManager,
    ids: list[str],
    target_format: str,
    bitrate: int = 320,
    output_dir: str | None = None,
    keep_structure: bool = True,
    roots: list[str] | None = None,
    folder: str | None = None,
    recursive: bool = True,
) -> Job:
    job_plan = plan(
        store, ids, target_format, bitrate, output_dir, keep_structure, roots,
        folder=folder, recursive=recursive,
    )
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        raise RuntimeError("未找到 ffmpeg，请检查 tools/ffmpeg.exe 或 PATH")
    ensure_ffmpeg_on_path()
    fmt = FORMATS[target_format]

    def worker(job: Job) -> dict[str, Any]:
        done = failed = skipped = 0
        failures: list[str] = []
        for index, item in enumerate(job_plan["items"], start=1):
            if job.cancel.is_set():
                break
            source = Path(item["source"])
            destination = Path(item["destination"])
            job.progress(index - 1, len(job_plan["items"]), current=destination.name)
            try:
                if not source.exists():
                    raise FileNotFoundError(str(source))
                destination.parent.mkdir(parents=True, exist_ok=True)
                if destination.exists() and destination.stat().st_size > 0:
                    skipped += 1
                    continue
                command = [
                    str(ffmpeg), "-y", "-hide_banner", "-loglevel", "error",
                    "-i", str(source), "-vn", "-map_metadata", "0",
                    *fmt["args"](int(bitrate)),
                    str(destination),
                ]
                result = subprocess.run(
                    command, capture_output=True, text=True, timeout=1800,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                if result.returncode != 0:
                    raise RuntimeError((result.stderr or "ffmpeg 转换失败").strip()[-400:])
                done += 1
            except Exception as exc:  # noqa: BLE001
                failed += 1
                message = f"{source.name}: {exc}"
                failures.append(message)
                job.log(message, "warn")
            finally:
                job.progress(index, len(job_plan["items"]))
        job.message = f"转换 {done}，跳过 {skipped}，失败 {failed}"
        return {
            "converted": done,
            "skipped": skipped,
            "failed": failed,
            "failures": failures[:50],
            "root": job_plan["root"],
            "format": target_format,
            "elapsed": round(time.time() - (job.started_at or time.time()), 1),
        }

    job = jobs.start("convert", f"转码为 {fmt['label']} · {len(job_plan['items'])} 首", len(job_plan["items"]), worker)
    job.log(f"输出目录：{job_plan['root']}")
    return job


def quality_rows(tracks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for track in tracks:
        bitrate = int(track.get("bitrate") or 0)
        ext = (track.get("ext") or "").lower().lstrip(".")
        lossless = ext in ("flac", "wav", "ape", "aiff", "aif", "dsf", "dff", "wv")
        rating = "无损" if lossless else ("高" if bitrate >= 256 else ("中" if bitrate >= 160 else "低"))
        rows.append({
            "id": track["id"],
            "title": track.get("title") or track.get("filename"),
            "artist": track.get("artist") or "",
            "ext": ext,
            "bitrate": bitrate,
            "sample_rate": int(track.get("sample_rate") or 0),
            "duration": float(track.get("duration") or 0),
            "size": int(track.get("size") or 0),
            "lossless": lossless,
            "rating": rating,
            "language": track.get("language") or "unknown",
        })
    return rows
