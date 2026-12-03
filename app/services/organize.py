"""Organize the library into language folders (copy / move / split)."""
from __future__ import annotations

import shutil
import time
from pathlib import Path
from typing import Any

from ..config import output_root
from ..library import sanitize_filename, safe_component
from ..store import Store
from ..classify.langs import display
from ..classify.pipeline import Job, JobManager

LAYOUTS = {
    "language": "按语种",
    "language_artist": "按语种 / 歌手",
    "flat": "全部平铺",
}


def _tracks(store: Store, scope: str, ids: list[str] | None) -> list[dict[str, Any]]:
    if scope == "selected" and ids:
        tracks = store.get_tracks_by_ids(ids)
        return [t for t in tracks if not t.get("missing")]
    rows, _total = store.list_tracks(limit=500000, sort="path", include_missing=False)
    return rows


def build_plan(
    store: Store,
    settings: dict[str, Any],
    scope: str = "selected",
    ids: list[str] | None = None,
    only_analyzed: bool = True,
    include_unknown: bool = False,
    action: str = "copy",
    layout: str | None = None,
    split_limit: int | None = None,
    template: str | None = None,
    target_root: str | None = None,
) -> dict[str, Any]:
    out_cfg = settings.get("output", {})
    action = action or out_cfg.get("action", "copy")
    layout = layout or out_cfg.get("layout", "language")
    split_limit = int(split_limit if split_limit is not None else out_cfg.get("split_limit", 0) or 0)
    template = template or out_cfg.get("filename_template", "{artist} - {title}")
    root = Path(target_root).expanduser() if target_root else output_root(settings)
    tracks = _tracks(store, scope, ids)
    items: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    used_dest: set[str] = set()
    total_bytes = 0
    accepted = 0
    for track in tracks:
        analysis = track.get("analysis")
        language = track.get("language") or "unknown"
        if only_analyzed and not analysis:
            skipped.append({"id": track.get("id"), "title": track.get("title"), "reason": "尚未分析"})
            continue
        if language == "unknown" and not include_unknown:
            skipped.append({"id": track.get("id"), "title": track.get("title"), "reason": "语种未识别"})
            continue
        parts: list[str] = []
        if layout == "language":
            parts.append(display(language))
        elif layout == "language_artist":
            parts.append(display(language))
            parts.append(safe_component(track.get("artist") or "未知歌手"))
        if split_limit > 0:
            batch = accepted // split_limit + 1
            parts.append(f"第{batch:03d}批")
        filename = (
            template.replace("{artist}", track.get("artist") or "未知歌手")
            .replace("{title}", track.get("title") or Path(track["filename"]).stem)
            .replace("{language}", display(language))
            .replace("{lang}", language)
            .replace("{album}", track.get("album") or "")
        )
        filename = sanitize_filename(filename, fallback=Path(track["filename"]).stem)
        ext = (track.get("ext") or Path(track["filename"]).suffix.lstrip(".")).lower().lstrip(".")
        if ext and not filename.lower().endswith("." + ext):
            filename = f"{filename}.{ext}"
        destination = root.joinpath(*[part for part in parts if part], filename)
        candidate = destination
        counter = 2
        while str(candidate).lower() in used_dest:
            candidate = destination.with_name(f"{destination.stem} ({counter}){destination.suffix}")
            counter += 1
        used_dest.add(str(candidate).lower())
        built = {
            "id": track.get("id"),
            "title": track.get("title") or track["filename"],
            "artist": track.get("artist") or "",
            "source": track["path"],
            "destination": str(candidate),
            "language": language,
            "size": int(track.get("size") or 0),
            "action": action,
        }
        total_bytes += built["size"]
        items.append(built)
        accepted += 1
    return {
        "root": str(root),
        "action": action,
        "layout": layout,
        "split_limit": split_limit,
        "template": template,
        "summary": {
            "planned": len(items),
            "skipped": len(skipped),
            "bytes": total_bytes,
            "languages": len({item["language"] for item in items}),
        },
        "items": items,
        "skipped": skipped[:200],
    }


def execute(store: Store, jobs: JobManager, plan: dict[str, Any]) -> Job:
    items = plan["items"]

    def worker(job: Job) -> dict[str, Any]:
        copied = moved = failed = 0
        failures: list[str] = []
        for index, item in enumerate(items, start=1):
            if job.cancel.is_set():
                break
            source = Path(item["source"])
            destination = Path(item["destination"])
            job.progress(index - 1, len(items), current=destination.name)
            try:
                if not source.exists():
                    raise FileNotFoundError(str(source))
                destination.parent.mkdir(parents=True, exist_ok=True)
                if destination.exists() and destination.stat().st_size == source.stat().st_size:
                    copied += 1
                    job.log(f"已存在，跳过：{destination.name}")
                    continue
                if plan["action"] == "move":
                    shutil.move(str(source), str(destination))
                    moved += 1
                else:
                    shutil.copy2(str(source), str(destination))
                    copied += 1
            except Exception as exc:  # noqa: BLE001
                failed += 1
                message = f"{source.name}: {exc}"
                failures.append(message)
                job.log(message, "warn")
            finally:
                job.progress(index, len(items))
        job.message = f"复制 {copied}，移动 {moved}，失败 {failed}"
        return {
            "copied": copied,
            "moved": moved,
            "failed": failed,
            "failures": failures[:50],
            "root": plan["root"],
            "elapsed": round((job.finished_at or time.time()) - (job.started_at or time.time()), 1),
        }

    job = jobs.start("organize", f"{'移动' if plan['action'] == 'move' else '复制'}到分类目录 · {len(items)} 首", len(items), worker)
    job.log(f"目标目录：{plan['root']}")
    return job
