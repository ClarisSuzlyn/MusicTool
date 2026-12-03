"""Playlist generation from a folder, and extraction of matched library files.

The generator works without the database: point it at a folder of audio files,
and it turns tags/filenames into a clean, ordered playlist you can export as
TXT, CSV, XLSX or DOCX.
"""
from __future__ import annotations

import csv
import os
import re
from pathlib import Path
from typing import Any, Iterable

from ..config import SUPPORTED_EXTENSIONS, app_home
from ..library import parse_filename, read_metadata, sanitize_filename

TEMPLATES = {
    "title_artist": "歌名 - 歌手",
    "artist_title": "歌手 - 歌名",
    "title": "只要歌名",
    "custom": "自定义模板",
}

EXPORT_FORMATS = {
    "txt": "纯文本（每行一首）",
    "csv": "CSV 表格（Excel 可直接打开）",
    "xlsx": "Excel 工作簿",
    "docx": "Word 文档",
    "markdown": "Markdown 列表",
}

_SORTS = ("filename", "title", "artist", "path")
_DEFAULT_TEMPLATE = "{artist} - {title}"


def _walk(folder: str, recursive: bool) -> list[Path]:
    root = Path(folder).expanduser()
    if not root.is_dir():
        raise FileNotFoundError(str(root))
    found: list[Path] = []
    if recursive:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if not d.startswith((".", "$", "~"))]
            for name in filenames:
                path = Path(dirpath) / name
                if path.suffix.lower() in SUPPORTED_EXTENSIONS:
                    found.append(path)
    else:
        for path in root.iterdir():
            if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS:
                found.append(path)
    return found


def _clean_template(template: str) -> str:
    value = (template or _DEFAULT_TEMPLATE).strip() or _DEFAULT_TEMPLATE
    # Only allow our documented placeholders; everything else is literal text.
    return value


def render_line(entry: dict[str, Any], template: str = _DEFAULT_TEMPLATE, include_ext: bool = False) -> str:
    values = {
        "artist": entry.get("artist") or "",
        "title": entry.get("title") or "",
        "album": entry.get("album") or "",
        "filename": entry.get("filename") or "",
        "ext": (entry.get("ext") or "").lstrip("."),
        "index": entry.get("index") or "",
        "path": entry.get("path") or "",
    }
    line = _clean_template(template)
    for key, value in values.items():
        line = line.replace("{" + key + "}", str(value))
    if include_ext and "{ext}" not in template:
        ext = values["ext"]
        if ext:
            line = f"{line}.{ext}"
    # Tidy dangling separators when artist/album is empty.
    line = re.sub(r"\s+", " ", line).strip(" -_—–")
    return line or values["title"] or values["filename"]


def collect(
    folder: str,
    *,
    recursive: bool = True,
    use_metadata: bool = True,
    default_template: str = _DEFAULT_TEMPLATE,
    include_ext: bool = False,
    numbered: bool = False,
    dedupe: bool = True,
    sort: str = "filename",
    limit: int | None = None,
) -> dict[str, Any]:
    """Read a folder and return formatted playlist entries (no DB needed)."""
    paths = _walk(folder, recursive)
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    duplicates = 0
    for path in paths:
        title = artist = album = ""
        duration = 0.0
        if use_metadata:
            try:
                meta = read_metadata(str(path))
            except Exception:
                meta = {}
            title = str(meta.get("title") or "").strip()
            artist = str(meta.get("artist") or "").strip()
            album = str(meta.get("album") or "").strip()
            duration = float(meta.get("duration") or 0)
        if not title or not artist:
            parsed = parse_filename(path.name, path.parent.name)
            title = title or parsed["title"] or path.stem
            artist = artist or parsed["artist"]
        entry = {
            "filename": path.name,
            "path": str(path),
            "title": title or path.stem,
            "artist": artist,
            "album": album,
            "ext": path.suffix.lower(),
            "duration": duration,
            "size": path.stat().st_size if path.exists() else 0,
        }
        key = f"{entry['artist']}\u0000{entry['title']}".lower()
        if dedupe and key in seen:
            duplicates += 1
            continue
        seen.add(key)
        rows.append(entry)
    if sort in ("title", "artist"):
        rows.sort(key=lambda item: (str(item.get(sort) or "").lower(), item["filename"].lower()))
    elif sort == "path":
        rows.sort(key=lambda item: item["path"].lower())
    else:
        rows.sort(key=lambda item: item["filename"].lower())
    for index, entry in enumerate(rows, 1):
        entry["index"] = index
        line = render_line(entry, default_template, include_ext)
        entry["line"] = f"{index}. {line}" if numbered else line
    if limit:
        rows = rows[:limit]
    return {
        "folder": str(Path(folder).expanduser()),
        "total": len(rows),
        "duplicates": duplicates,
        "template": default_template,
        "include_ext": include_ext,
        "numbered": numbered,
        "items": rows,
    }


def _playlist_dir() -> Path:
    path = app_home() / "playlists"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _default_name(folder: str, fmt: str) -> str:
    base = sanitize_filename(Path(folder).name or "playlist")
    from datetime import datetime
    return f"{base}-{datetime.now():%Y%m%d-%H%M%S}.{fmt}"


def export(
    folder: str,
    *,
    fmt: str = "txt",
    recursive: bool = True,
    use_metadata: bool = True,
    template: str = _DEFAULT_TEMPLATE,
    include_ext: bool = False,
    numbered: bool = False,
    dedupe: bool = True,
    sort: str = "filename",
    output_path: str | None = None,
) -> dict[str, Any]:
    fmt = (fmt or "txt").lower()
    if fmt not in EXPORT_FORMATS:
        raise ValueError(f"不支持的导出格式: {fmt}")
    data = collect(
        folder, recursive=recursive, use_metadata=use_metadata,
        default_template=template, include_ext=include_ext, numbered=numbered,
        dedupe=dedupe, sort=sort,
    )
    rows = data["items"]
    target = Path(output_path).expanduser() if output_path else _playlist_dir() / _default_name(folder, fmt)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        stem, suffix = target.stem, target.suffix
        counter = 2
        while target.exists():
            target = target.with_name(f"{stem} ({counter}){suffix}")
            counter += 1

    if fmt == "txt":
        text = "\n".join(str(row["line"]) for row in rows) + ("\n" if rows else "")
        target.write_text(text, encoding="utf-8-sig")
    elif fmt == "markdown":
        lines = [f"# {Path(folder).name or '播放列表'}", "", f"共 {len(rows)} 首", ""]
        lines.extend(row["line"] if numbered else f"{row['index']}. {row['line']}" for row in rows)
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    elif fmt == "csv":
        with target.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["序号", "歌名", "歌手", "专辑", "时长(秒)", "格式", "文件名", "完整路径"])
            for row in rows:
                writer.writerow([
                    row["index"], row["title"], row["artist"], row["album"],
                    round(row.get("duration") or 0, 1), row["ext"], row["filename"], row["path"],
                ])
    elif fmt == "xlsx":
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill

        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "歌单"
        headers = ["序号", "歌名", "歌手", "专辑", "时长", "格式", "文件名", "完整路径"]
        sheet.append(headers)
        fill = PatternFill("solid", fgColor="1B2A4A")
        for cell in sheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = fill
        for row in rows:
            sheet.append([
                row["index"], row["title"], row["artist"], row["album"],
                _duration_text(row.get("duration") or 0), row["ext"],
                row["filename"], row["path"],
            ])
        widths = [7, 34, 24, 24, 10, 8, 42, 70]
        for index, width in enumerate(widths, 1):
            sheet.column_dimensions[chr(64 + index)].width = width
        sheet.freeze_panes = "A2"
        for row in sheet.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = Alignment(vertical="center")
        workbook.save(target)
    elif fmt == "docx":
        from docx import Document
        from docx.shared import Pt

        document = Document()
        document.add_heading(f"{Path(folder).name or '播放列表'}", level=1)
        document.add_paragraph(f"共 {len(rows)} 首 · 由 MusicTool 生成")
        table = document.add_table(rows=1, cols=4)
        table.style = "Light Grid Accent 1"
        for cell, text in zip(table.rows[0].cells, ["序号", "歌名", "歌手", "格式"]):
            cell.text = text
            for paragraph in cell.paragraphs:
                for run in paragraph.runs:
                    run.bold = True
        for row in rows:
            cells = table.add_row().cells
            cells[0].text = str(row["index"])
            cells[1].text = str(row["title"])
            cells[2].text = str(row["artist"])
            cells[3].text = str(row["ext"]).lstrip(".")
        for paragraph in document.paragraphs:
            for run in paragraph.runs:
                run.font.size = Pt(10.5)
        document.save(target)
    else:  # pragma: no cover - guarded above
        raise ValueError(f"不支持的导出格式: {fmt}")

    return {
        "path": str(target),
        "format": fmt,
        "rows": len(rows),
        "folder": data["folder"],
        "duplicates": data["duplicates"],
    }


def _duration_text(seconds: float) -> str:
    total = int(seconds or 0)
    return f"{total // 60}:{total % 60:02d}" if total else ""


def copy_matches(
    store: Any,
    jobs: Any,
    ids: Iterable[str],
    target_root: str,
    *,
    action: str = "copy",
    template: str = "{artist} - {title}",
) -> Any:
    """Copy/move matched library files into a flat playlist folder."""
    wanted = [str(i) for i in ids]
    if not wanted:
        raise ValueError("没有匹配到可提取的曲目")
    if not target_root:
        raise ValueError("请选择提取目标文件夹")
    action = "move" if action == "move" else "copy"
    tracks = store.get_tracks_by_ids(wanted)
    if not tracks:
        raise ValueError("曲目不存在或已从音乐库移除")
    root = Path(target_root).expanduser()
    root.mkdir(parents=True, exist_ok=True)

    def worker(job: Any) -> dict[str, Any]:
        done = moved = copied = failed = 0
        failures: list[dict[str, str]] = []
        for track in tracks:
            job.progress(done, len(tracks), str(track.get("title") or track.get("filename") or ""))
            source = Path(str(track.get("path") or ""))
            if not source.is_file():
                failed += 1
                failures.append({"path": str(source), "error": "源文件不存在"})
                done += 1
                continue
            name = render_line({
                "artist": track.get("artist") or "",
                "title": track.get("title") or source.stem,
                "filename": source.name,
                "ext": source.suffix,
            }, template, include_ext=True)
            filename = sanitize_filename(name) or source.name
            if not Path(filename).suffix:
                filename += source.suffix
            destination = root / filename
            counter = 2
            while destination.exists():
                destination = root / f"{Path(filename).stem} ({counter}){source.suffix}"
                counter += 1
            try:
                if action == "move":
                    source.replace(destination)
                    moved += 1
                else:
                    import shutil
                    shutil.copy2(source, destination)
                    copied += 1
            except Exception as exc:  # noqa: BLE001
                failed += 1
                failures.append({"path": str(source), "error": str(exc)})
                job.log(f"失败：{source.name} · {exc}", "warn")
            done += 1
        job.progress(done, len(tracks), message=f"完成：{copied + moved} 个文件")
        return {
            "root": str(root), "copied": copied, "moved": moved,
            "failed": failed, "failures": failures[:20], "total": len(tracks),
        }

    return jobs.start("playlist", "按歌单提取文件", len(tracks), worker)
