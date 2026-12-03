"""JSON API used by the web UI and the pywebview shell."""
from __future__ import annotations

import copy
import os
import threading
import time
from pathlib import Path
from typing import Any, Callable

from .config import (
    APP_NAME, APP_VERSION, PRESETS, SUPPORTED_EXTENSIONS, apply_preset,
    classify_signature, database_path, default_models_dir, deep_merge,
    invalidate_cache, load_settings, save_settings, settings_path,
)
from .classify.engine import engine_status
from .classify.langs import LANGUAGE_DISPLAY
from .classify.name_rules import classify_name
from .classify.pipeline import MODE_HINTS, MODE_LABELS, BusyError, ClassifyPipeline, Job, JobManager
from . import dialogs
from .library import cached_cover, iter_audio_files, scan, track_id
from .store import Store
from .services import compare as compare_service
from .services import convert as convert_service
from .services import diagnose as diagnose_service
from .services import models as models_service
from .services import organize as organize_service
from .services import playlist as playlist_service
from .services import report as report_service
from .services import toolbox as toolbox_service

LANGUAGES = ["zh", "ja", "ko", "en", "other", "instrumental", "unknown"]
CORRECTABLE = {"zh", "ja", "ko", "en", "other", "instrumental"}


class Api:
    def __init__(self, store: Store, jobs: JobManager) -> None:
        self.store = store
        self.jobs = jobs
        self.pipeline = ClassifyPipeline(store, jobs)
        self.started_at = time.time()
        self._dialog_lock = threading.Lock()

    # ------------------------------------------------------------- helpers
    def settings(self) -> dict[str, Any]:
        return load_settings()

    def bootstrap(self) -> dict[str, Any]:
        settings = self.settings()
        stats = self.store.stats()
        return {
            "app": {
                "name": APP_NAME,
                "version": APP_VERSION,
                "settings_path": str(settings_path()),
                "database": str(database_path()),
                "home": str(Path(settings_path()).parent),
                "uptime": round(time.time() - self.started_at, 1),
                "signature": classify_signature(settings),
            },
            "settings": settings,
            "stats": stats,
            "engine": engine_status(settings),
            "languages": LANGUAGE_DISPLAY,
            "modes": {key: {"label": MODE_LABELS[key], "hint": MODE_HINTS[key]} for key in MODE_LABELS},
            "presets": PRESETS,
            "layouts": organize_service.LAYOUTS,
            "formats": {key: {"label": value["label"], "lossless": value["lossless"]} for key, value in convert_service.FORMATS.items()},
            "bitrates": convert_service.BITRATES,
            "playlist_templates": playlist_service.TEMPLATES,
            "playlist_formats": playlist_service.EXPORT_FORMATS,
            "extensions": SUPPORTED_EXTENSIONS,
            "models_dir": str(default_models_dir()),
            "model_catalog": models_service.catalog(),
        }

    def download_model(self, payload: dict[str, Any]) -> dict[str, Any]:
        name = str(payload.get("name") or "").strip()
        if not name:
            raise ValueError("缺少模型名称")
        if not any(item["name"] == name for item in models_service.CATALOG):
            raise ValueError(f"未知模型：{name}")
        settings = self.settings()

        def worker(job) -> dict[str, Any]:
            def on_progress(done: int, total: int, detail: str) -> None:
                job.progress(done, total, detail, detail)

            result = models_service.download(settings, name, job.log, on_progress, job.cancel, job.pause)
            return result

        job = self.jobs.start("model", f"下载模型 {name}", total=100, worker=worker)
        return job.to_dict()

    def list_track_ids(self, params: dict[str, Any]) -> dict[str, Any]:
        ids = self.store.list_track_ids(
            query=str(params.get("query") or ""),
            language=str(params.get("language") or ""),
            folder=str(params.get("folder") or ""),
            include_missing=bool(params.get("include_missing")),
        )
        return {"ids": ids, "total": len(ids)}

    def clear_library(self) -> dict[str, Any]:
        result = self.store.clear_library()
        return {**result, "ok": True}


    # -------------------------------------------------------------- library
    def list_tracks(self, params: dict[str, Any]) -> dict[str, Any]:
        limit = max(1, min(500, int(params.get("limit") or 60)))
        offset = max(0, int(params.get("offset") or 0))
        rows, total = self.store.list_tracks(
            query=str(params.get("query") or ""),
            language=str(params.get("language") or ""),
            sort=str(params.get("sort") or "recent"),
            offset=offset,
            limit=limit,
            folder=str(params.get("folder") or ""),
            include_missing=bool(params.get("include_missing")),
        )
        return {"items": rows, "total": total, "offset": offset, "limit": limit}

    def track_detail(self, track_id_value: str) -> dict[str, Any]:
        track = self.store.get_track(track_id_value)
        if not track:
            raise KeyError("曲目不存在")
        cover = None
        try:
            path, mime = cached_cover(track["id"], track["path"])
            cover = {"url": f"/api/cover/{track['id']}?v={int(float(track.get('mtime') or 0))}", "mime": mime}
        except Exception:
            cover = None
        track["cover"] = cover
        return track

    def cover(self, track_id_value: str) -> tuple[bytes, str]:
        track = self.store.get_track(track_id_value)
        if not track:
            raise KeyError("曲目不存在")
        path, mime = cached_cover(track["id"], track["path"])
        return path.read_bytes(), mime

    def add_folder(self, path: str) -> dict[str, Any]:
        folder = Path(path).expanduser()
        if not folder.is_dir():
            raise ValueError("目录不存在")
        settings = self.settings()
        paths = settings["library"].setdefault("paths", [])
        if str(folder) not in paths:
            paths.append(str(folder))
            save_settings(settings)
        return {"paths": paths}

    def remove_folder(self, path: str) -> dict[str, Any]:
        settings = self.settings()
        settings["library"]["paths"] = [p for p in settings["library"].get("paths", []) if p != path]
        save_settings(settings)
        return {"paths": settings["library"]["paths"]}

    def pick_folder(self) -> dict[str, Any]:
        # A double-click / duplicated listener must never open two dialogs.
        if not self._dialog_lock.acquire(blocking=False):
            return {"path": "", "busy": True}
        try:
            import webview
            window = webview.active_window()
            if window is None:
                # `--web` mode has no pywebview window; ask Windows directly.
                return {"path": dialogs.pick("folder")}
            dialog_type = getattr(getattr(webview, "FileDialog", None), "FOLDER", None)
            result = window.create_file_dialog(dialog_type or webview.FOLDER_DIALOG)
            path = result[0] if result else ""
            return {"path": path}
        finally:
            self._dialog_lock.release()

    def pick_file(self) -> dict[str, Any]:
        if not self._dialog_lock.acquire(blocking=False):
            return {"path": "", "busy": True}
        try:
            import webview
            window = webview.active_window()
            if window is None:
                return {"path": dialogs.pick("file")}
            dialog_type = getattr(getattr(webview, "FileDialog", None), "OPEN", None)
            try:
                result = window.create_file_dialog(
                    dialog_type or webview.OPEN_DIALOG,
                    allow_multiple=False,
                    file_types=("文本文件 (*.txt;*.csv;*.m3u;*.m3u8)", "所有文件 (*.*)"),
                )
            except TypeError:
                result = window.create_file_dialog(dialog_type or webview.OPEN_DIALOG)
            path = result[0] if result else ""
            return {"path": path}
        finally:
            self._dialog_lock.release()

    def read_text(self, payload: dict[str, Any]) -> dict[str, Any]:
        path = Path(str(payload.get("path") or ""))
        if not path.is_file():
            raise FileNotFoundError(f"文件不存在：{path}")
        if path.suffix.lower() not in {".txt", ".csv", ".m3u", ".m3u8", ".log", ".md"}:
            raise ValueError("只支持 txt/csv/m3u/m3u8 文本歌单")
        if path.stat().st_size > 3 * 1024 * 1024:
            raise ValueError("文本文件超过 3 MB")
        raw = path.read_bytes()
        for encoding in ("utf-8-sig", "utf-8", "gb18030", "big5"):
            try:
                text = raw.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        else:
            text = raw.decode("utf-8", errors="replace")
        return {"path": str(path), "text": text, "lines": len([x for x in text.splitlines() if x.strip()])}

    def quit(self) -> dict[str, Any]:
        """Stop the local server and the desktop window after the response is sent."""
        try:
            settings = self.settings()
            for job in self.jobs.list(limit=50):
                if job.kind == "model" and job.status in {"queued", "running"}:
                    name = str(job.title or "").split()[-1]
                    if name:
                        models_service.remove_partial(settings, name)
                        job.cancel.set()
        except Exception:
            pass
        threading.Timer(0.35, lambda: os._exit(0)).start()
        return {"ok": True}

    def start_scan(self, payload: dict[str, Any]) -> dict[str, Any]:
        settings = self.settings()
        if payload.get("recursive") is not None:
            settings["library"]["recursive"] = bool(payload["recursive"])
        roots = [str(p) for p in (payload.get("paths") or settings["library"].get("paths") or [])]
        roots = [p for p in roots if Path(p).is_dir()]
        if not roots:
            raise ValueError("请先添加至少一个音乐目录")

        def worker(job):
            def progress(done: int, total: int | None, current: str) -> None:
                job.progress(done, total, current=current)
            report = scan(self.store, settings, roots, on_progress=progress, cancel=job.cancel)
            job.message = (
                f"新增 {report['added']}，更新 {report['updated']}，未变 {report['unchanged']}"
                f"，失败 {len(report['errors'])}"
            )
            self.store.set_meta("last_scan", str(time.time()))
            self.store.set_meta("library", "|".join(roots))
            return report

        job = self.jobs.start("scan", "扫描音乐库", 0, worker, exclusive=True)
        job.log("扫描目录：" + "；".join(roots))
        return job.to_dict()

    # ---------------------------------------------------------------- class
    def start_classify(self, payload: dict[str, Any]) -> dict[str, Any]:
        mode = str(payload.get("mode") or "standard")
        scope = str(payload.get("scope") or "unanalyzed")
        ids = [str(i) for i in payload.get("ids") or []]
        limit = payload.get("limit")
        job = self.pipeline.start(
            scope=scope,
            ids=ids,
            limit=int(limit) if limit else None,
            mode=mode,
            preset=payload.get("preset") or None,
            recheck_instrumental=bool(payload.get("recheck_instrumental")),
            skip_analyzed=bool(payload.get("skip_analyzed", True)),
        )
        return job.to_dict()

    def preview_name(self, payload: dict[str, Any]) -> dict[str, Any]:
        settings = self.settings()
        result = classify_name(
            str(payload.get("title") or ""),
            str(payload.get("artist") or ""),
            str(payload.get("filename") or ""),
            settings,
        )
        return {
            "language": result.language,
            "confidence": result.confidence,
            "source": result.source,
            "reasons": result.reasons,
            "need_audio": result.need_audio,
            "matched": result.matched,
        }

    def correction(self, payload: dict[str, Any]) -> dict[str, Any]:
        track_id_value = str(payload.get("track_id") or "")
        language = str(payload.get("language") or "")
        if language not in CORRECTABLE:
            raise ValueError("无效的语种")
        track = self.store.get_track(track_id_value)
        if not track:
            raise KeyError("曲目不存在")
        note = str(payload.get("note") or "")
        self.store.save_correction(track_id_value, language, note)
        rule = None
        if str(track.get("title") or "").strip():
            rule = self.store.save_manual_rule(
                str(track.get("artist") or ""), str(track.get("title") or ""),
                language, language == "instrumental", note,
            )
        return {"ok": True, "track_id": track_id_value, "language": language, "manual_rule": rule}

    def clear_correction(self, track_id_value: str) -> dict[str, Any]:
        self.store.clear_correction(track_id_value)
        return {"ok": True}

    # ------------------------------------------------------ manual library
    def manual_library(self, params: dict[str, Any]) -> dict[str, Any]:
        offset = max(0, int(params.get("offset") or 0))
        limit = max(1, min(1000, int(params.get("limit") or 200)))
        rows, total = self.store.manual_rules(str(params.get("query") or ""), offset, limit)
        return {"items": rows, "total": total, "offset": offset, "limit": limit}

    def save_manual_rule(self, payload: dict[str, Any]) -> dict[str, Any]:
        language = str(payload.get("language") or "unknown")
        if language not in CORRECTABLE | {"unknown"}:
            raise ValueError("无效的语种")
        rule = self.store.save_manual_rule(
            str(payload.get("artist") or ""), str(payload.get("title") or ""),
            language, bool(payload.get("instrumental")),
            str(payload.get("note") or ""), payload.get("id") or None,
        )
        return {"ok": True, "rule": rule, "manual_entries": self.store.manual_count()}

    def delete_manual_rule(self, rule_id: str) -> dict[str, Any]:
        self.store.delete_manual_rule(rule_id)
        return {"ok": True, "manual_entries": self.store.manual_count()}

    def clear_manual_library(self) -> dict[str, Any]:
        result = self.store.clear_manual_library()
        return {**result, "ok": True}

    def apply_manual_library(self) -> dict[str, Any]:
        rules = self.store.all_manual_rules()
        if not rules:
            return {"matched": 0, "updated": 0, "tracks": 0}
        table = {rule["id"]: rule for rule in rules}
        tracks, _ = self.store.list_tracks(limit=200000, sort="path", include_missing=False)
        matched = updated = 0
        for track in tracks:
            key = self.store.manual_key(track.get("artist") or "", track.get("title") or "")
            rule = table.get(key)
            if not rule:
                continue
            matched += 1
            self.store.save_correction(
                track["id"],
                language=rule["language"],
                note=f"人工分类库：{rule.get('note') or '歌名+歌手精确匹配'}",
            )
            updated += 1
        return {"matched": matched, "updated": updated, "tracks": len(tracks)}

    # ----------------------------------------------------------------- jobs
    def job(self, job_id: str) -> dict[str, Any]:
        job = self.jobs.get(job_id)
        if not job:
            raise KeyError("任务不存在")
        return job.to_dict()

    def clear_jobs(self) -> dict[str, Any]:
        return {"removed": self.jobs.clear_history(), "ok": True}

    # --------------------------------------------------------------- report
    def report_summary(self) -> dict[str, Any]:
        return report_service.summary(self.store, self.settings())

    def export_report(self, payload: dict[str, Any]) -> dict[str, Any]:
        return report_service.export(self.store, self.settings(), str(payload.get("format") or "csv"))

    # -------------------------------------------------------------- compare
    def compare(self, payload: dict[str, Any]) -> dict[str, Any]:
        scope = str(payload.get("scope") or "selected")
        ids = [str(i) for i in payload.get("ids") or []]
        if scope == "selected" and ids:
            tracks = self.store.get_tracks_by_ids(ids)
        else:
            tracks, _ = self.store.list_tracks(limit=200000, sort="path", include_missing=False)
        references: list[dict[str, Any]] = []
        folder = str(payload.get("reference_folder") or "")
        if folder:
            references.extend(compare_service.entries_from_folder(folder))
        text = str(payload.get("reference_text") or "")
        if text.strip():
            references.extend(compare_service.entries_from_text(text))
        if not references:
            raise ValueError("请提供参考歌单文本或参考文件夹")
        return compare_service.compare(tracks, references)

    def compare_lists(self, payload: dict[str, Any]) -> dict[str, Any]:
        left: list[dict[str, Any]] = []
        right: list[dict[str, Any]] = []
        for side, target in (("left", left), ("right", right)):
            folder = str(payload.get(f"{side}_folder") or "").strip()
            text = str(payload.get(f"{side}_text") or "")
            if folder:
                target.extend(compare_service.entries_from_folder(folder))
            if text.strip():
                target.extend(compare_service.entries_from_text(text))
        if not left or not right:
            raise ValueError("请为左右两边都提供歌单文本或文件夹")
        return compare_service.compare_lists(left, right)

    # ------------------------------------------------------------- diagnose
    def diagnose(self, payload: dict[str, Any]) -> dict[str, Any]:
        folder = str(payload.get("folder") or "")
        if folder:
            return diagnose_service.diagnose(self.store, folder)
        return diagnose_service.diagnose_corrections(self.store)

    # ------------------------------------------------------------ playlists
    def playlist_preview(self, payload: dict[str, Any]) -> dict[str, Any]:
        folder = str(payload.get("folder") or "")
        if not folder:
            raise ValueError("请选择音乐文件夹")
        return playlist_service.collect(
            folder,
            recursive=bool(payload.get("recursive", True)),
            use_metadata=bool(payload.get("use_metadata", True)),
            default_template=str(payload.get("template") or "{artist} - {title}"),
            include_ext=bool(payload.get("include_ext")),
            numbered=bool(payload.get("numbered")),
            dedupe=bool(payload.get("dedupe", True)),
            sort=str(payload.get("sort") or "filename"),
            limit=int(payload["limit"]) if payload.get("limit") else None,
        )

    def playlist_export(self, payload: dict[str, Any]) -> dict[str, Any]:
        folder = str(payload.get("folder") or "")
        if not folder:
            raise ValueError("请选择音乐文件夹")
        return playlist_service.export(
            folder,
            fmt=str(payload.get("format") or "txt"),
            recursive=bool(payload.get("recursive", True)),
            use_metadata=bool(payload.get("use_metadata", True)),
            template=str(payload.get("template") or "{artist} - {title}"),
            include_ext=bool(payload.get("include_ext")),
            numbered=bool(payload.get("numbered")),
            dedupe=bool(payload.get("dedupe", True)),
            sort=str(payload.get("sort") or "filename"),
            output_path=payload.get("output_path") or None,
        )

    def playlist_copy(self, payload: dict[str, Any]) -> dict[str, Any]:
        return playlist_service.copy_matches(
            self.store,
            self.jobs,
            [str(i) for i in payload.get("ids") or []],
            str(payload.get("target_root") or ""),
            action=str(payload.get("action") or "copy"),
            template=str(payload.get("template") or "{artist} - {title}"),
        ).to_dict()

    # ------------------------------------------------------------- organize
    def organize_plan(self, payload: dict[str, Any]) -> dict[str, Any]:
        return organize_service.build_plan(
            self.store,
            self.settings(),
            scope=str(payload.get("scope") or "selected"),
            ids=[str(i) for i in payload.get("ids") or []],
            only_analyzed=bool(payload.get("only_analyzed", True)),
            include_unknown=bool(payload.get("include_unknown")),
            action=str(payload.get("action") or "copy"),
            layout=payload.get("layout") or None,
            split_limit=payload.get("split_limit"),
            template=payload.get("template") or None,
            target_root=payload.get("target_root") or None,
        )

    def organize_execute(self, payload: dict[str, Any]) -> dict[str, Any]:
        plan = payload.get("plan")
        if not isinstance(plan, dict) or not isinstance(plan.get("items"), list):
            raise ValueError("无效的分拣计划")
        if not plan["items"]:
            raise ValueError("没有需要处理的文件")
        return organize_service.execute(self.store, self.jobs, plan).to_dict()

    # -------------------------------------------------------------- convert
    def _library_roots(self) -> list[str]:
        settings = load_settings()
        return [str(p) for p in (settings.get("library", {}).get("paths") or []) if p]

    def convert_plan(self, payload: dict[str, Any]) -> dict[str, Any]:
        return convert_service.plan(
            self.store,
            [str(i) for i in payload.get("ids") or []],
            str(payload.get("format") or "mp3"),
            int(payload.get("bitrate") or 320),
            payload.get("output_dir") or None,
            bool(payload.get("keep_structure", True)),
            self._library_roots(),
            folder=payload.get("folder") or None,
            recursive=bool(payload.get("recursive", True)),
        )

    def convert_execute(self, payload: dict[str, Any]) -> dict[str, Any]:
        ids = [str(i) for i in payload.get("ids") or []]
        folder = payload.get("folder") or None
        if not ids and not folder:
            raise ValueError("请选择要转换的歌曲，或选择一个本地文件夹")
        return convert_service.start(
            self.store,
            self.jobs,
            ids,
            str(payload.get("format") or "mp3"),
            int(payload.get("bitrate") or 320),
            payload.get("output_dir") or None,
            bool(payload.get("keep_structure", True)),
            self._library_roots(),
            folder=folder,
            recursive=bool(payload.get("recursive", True)),
        ).to_dict()

    def quality(self, payload: dict[str, Any]) -> dict[str, Any]:
        ids = [str(i) for i in payload.get("ids") or []]
        if ids:
            tracks = self.store.get_tracks_by_ids(ids)
        else:
            tracks, _ = self.store.list_tracks(limit=200000, sort="path")
        return {"items": convert_service.quality_rows(tracks)}

    # ----------------------------------------------------------- integrations
    def tools(self) -> dict[str, Any]:
        return toolbox_service.list_tools(self.settings())

    def launch_tool(self, payload: dict[str, Any]) -> dict[str, Any]:
        key = str((payload or {}).get("key") or "")
        if not key:
            raise ValueError("缺少工具标识")
        return toolbox_service.launch_tool(self.settings(), key)

    def stop_tool(self, payload: dict[str, Any]) -> dict[str, Any]:
        key = str((payload or {}).get("key") or "")
        if not key:
            raise ValueError("缺少工具标识")
        return toolbox_service.stop_tool(self.settings(), key)

    def scan_encrypted(self, payload: dict[str, Any]) -> dict[str, Any]:
        folder = str((payload or {}).get("folder") or "").strip()
        if not folder:
            raise ValueError("请选择要扫描的目录")
        return toolbox_service.scan_encrypted(folder)

    def download_tool(self, payload: dict[str, Any]) -> dict[str, Any]:
        key = str((payload or {}).get("key") or "").strip()
        if not key:
            raise ValueError("缺少工具标识")
        tool = next((t for t in toolbox_service.TOOL_DEFS if t["key"] == key), None)
        if tool is None:
            raise KeyError(f"未知工具：{key}")
        if not tool.get("download_url"):
            raise ValueError("该工具没有可直接下载的 Windows 二进制")
        title = f"下载工具 {tool['label']}"

        def worker(job: Job) -> dict[str, Any]:
            settings = self.settings()
            return toolbox_service.download_tool(
                settings, key,
                progress=lambda done, total, detail: job.progress(done, total, detail, detail),
                cancel=job.cancel,
                pause=job.pause,
            )

        return self.jobs.start("tool", title, total=100, worker=worker).to_dict()

    # -------------------------------------------------------------- settings
    def update_settings(self, patch: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(patch, dict):
            raise ValueError("设置格式错误")
        current = self.settings()
        merged = deep_merge(copy.deepcopy(current), patch)
        merged = self._sanitize(merged)
        save_settings(merged)
        invalidate_cache()
        return {"settings": load_settings(force=True), "signature": classify_signature(merged)}

    def reset_settings(self) -> dict[str, Any]:
        from .config import DEFAULT_SETTINGS
        save_settings(copy.deepcopy(DEFAULT_SETTINGS))
        invalidate_cache()
        return {"settings": load_settings(force=True)}

    def _sanitize(self, settings: dict[str, Any]) -> dict[str, Any]:
        lib = settings.setdefault("library", {})
        lib["paths"] = [str(p) for p in lib.get("paths") or []]
        lib["recursive"] = bool(lib.get("recursive", True))
        lib["extensions"] = [str(e).lower().lstrip(".") for e in lib.get("extensions") or SUPPORTED_EXTENSIONS]
        cls = settings.setdefault("classify", {})
        cls["window_seconds"] = max(5, min(120, int(cls.get("window_seconds") or 30)))
        cls["max_windows"] = max(1, min(30, int(cls.get("max_windows") or 4)))
        cls["max_windows_strict"] = max(1, min(30, int(cls.get("max_windows_strict") or 6)))
        cls["max_windows_deep"] = max(1, min(60, int(cls.get("max_windows_deep") or 10)))
        cls["energy_threshold"] = max(0.0, min(0.5, float(cls.get("energy_threshold") or 0.005)))
        cls["active_ratio_min"] = max(0.0, min(1.0, float(cls.get("active_ratio_min") or 0.15)))
        thresholds = cls.setdefault("thresholds", {})
        for key, value in list(thresholds.items()):
            try:
                thresholds[key] = max(0.0, min(1.0, float(value)))
            except Exception:
                thresholds.pop(key, None)
        out = settings.setdefault("output", {})
        out["split_limit"] = max(0, min(100000, int(out.get("split_limit") or 0)))
        out["action"] = out.get("action") if out.get("action") in ("copy", "move") else "copy"
        model = settings.setdefault("model", {})
        model["backend"] = model.get("backend") if model.get("backend") in ("auto", "whisper", "faster-whisper") else "auto"
        model["device"] = model.get("device") if model.get("device") in ("auto", "cpu", "cuda") else "auto"
        tools = settings.setdefault("tools", {})
        for key in ("kugo_converter_path", "kugou_exporter_path", "gomusic_url"):
            tools[key] = str(tools.get(key) or "").strip()
        return settings




