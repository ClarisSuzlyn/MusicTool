"""Reports, CSV/JSON export and library health summary."""
from __future__ import annotations

import csv
import json
import time
from pathlib import Path
from typing import Any

from ..config import APP_VERSION, PRESETS, app_home, classify_signature
from ..classify.engine import engine_status
from ..classify.langs import display
from ..store import Store
from . import diagnose as diagnose_service

CSV_COLUMNS = [
    "title", "artist", "album", "language", "language_display", "confidence",
    "instrumental", "source", "corrected", "duration", "bitrate", "ext",
    "path", "analyzed_at",
]


def summary(store: Store, settings: dict[str, Any]) -> dict[str, Any]:
    stats = store.stats()
    meta = {
        "library": store.get_meta("library"),
        "scan": store.get_meta("last_scan"),
        "analysis": store.get_meta("last_analysis"),
    }
    return {
        "app": {"version": APP_VERSION, "signature": classify_signature(settings)},
        "stats": stats,
        "engine": engine_status(settings),
        "meta": meta,
        "presets": PRESETS,
    }


def rows_for_export(store: Store) -> list[dict[str, Any]]:
    rows, _total = store.list_tracks(limit=500000, sort="path")
    out = []
    for track in rows:
        if not track.get("analysis"):
            continue
        out.append({
            "title": track.get("title") or "",
            "artist": track.get("artist") or "",
            "album": track.get("album") or "",
            "language": track.get("language") or "unknown",
            "language_display": display(track.get("language") or "unknown"),
            "confidence": round(float(track.get("confidence") or 0), 4),
            "instrumental": bool(track.get("instrumental")),
            "source": track.get("source") or "",
            "corrected": bool(track.get("corrected")),
            "duration": round(float(track.get("duration") or 0), 2),
            "bitrate": int(track.get("bitrate") or 0),
            "ext": track.get("ext") or "",
            "path": track.get("path") or "",
            "analyzed_at": track.get("analysis", {}).get("analyzed_at") or 0,
        })
    return out


def export(store: Store, settings: dict[str, Any], fmt: str = "csv") -> dict[str, Any]:
    folder = app_home() / "reports"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    rows = rows_for_export(store)
    if fmt == "csv":
        path = folder / f"music-report-{stamp}.csv"
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
            writer.writeheader()
            for row in rows:
                writer.writerow({key: row.get(key, "") for key in CSV_COLUMNS})
    elif fmt == "json":
        path = folder / f"music-report-{stamp}.json"
        payload = {
            "version": APP_VERSION,
            "generated_at": time.time(),
            "signature": classify_signature(settings),
            "stats": store.stats(),
            "tracks": rows,
        }
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    elif fmt == "markdown":
        path = folder / f"music-report-{stamp}.md"
        path.write_text(render_markdown(store, settings), encoding="utf-8")
    else:
        raise ValueError(f"未知导出格式：{fmt}")
    return {"path": str(path), "rows": len(rows), "format": fmt}


def render_markdown(store: Store, settings: dict[str, Any]) -> str:
    stats = store.stats()
    lines = [
        f"# MusicTool 音乐分类报告",
        "",
        f"- 生成时间：{time.strftime('%Y-%m-%d %H:%M:%S')}",
        f"- 歌曲总数：{stats.get('total', 0)}",
        f"- 已分析：{stats.get('analyzed', 0)}",
        f"- 人工修正：{stats.get('manual', 0)}",
        f"- 纯音乐：{stats.get('instrumental', 0)}",
        f"- 平均置信度：{round(float(stats.get('avg_confidence') or 0) * 100, 1)}%",
        "",
        "## 语种分布",
        "",
        "| 语种 | 数量 |",
        "| --- | --- |",
    ]
    for key, count in (stats.get("by_language") or {}).items():
        lines.append(f"| {display(key)} | {count} |")
    try:
        accuracy = diagnose_service.diagnose_corrections(store)["summary"]
        lines += [
            "",
            "## 人工修正后的模型准确率",
            "",
            f"- 已修正样本：{accuracy['checked']}",
            f"- 与修正一致：{accuracy['correct']}（{accuracy['accuracy']}%）",
        ]
    except Exception:
        pass
    lines += ["", "## 运行配置", "", f"- 分类签名：`{classify_signature(settings)}`", ""]
    return "\n".join(lines)
