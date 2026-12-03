"""Background jobs and the classification pipeline."""
from __future__ import annotations

import copy
import json
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable

from ..config import apply_preset, classify_signature, load_settings
from ..models import Analysis
from ..store import Store
from .engine import AudioEngine, analyze_track
from .langs import normalize
from .name_rules import classify_name
from .scoring import decide

MODE_LABELS = {
    "name": "文件名速判",
    "fast": "极速扫描",
    "standard": "标准分析",
    "strict": "严格复核",
    "deep": "深度复核",
}
MODE_HINTS = {
    "name": "只读文件名与元数据，不加载模型；最快，但拉丁文/汉字歌曲需要人工确认。",
    "fast": "只采样 1 个片段且不做转录，适合先跑一遍大库。",
    "standard": "默认 4 个 30 秒窗口，逐窗语言分布 + 转录校验，平衡速度与准确率。",
    "strict": "默认 6 个窗口，提高置信度门槛并做转录校验，减少误判。",
    "deep": "默认 10 个窗口，全部重新采样并转录，最慢也最准，适合抽检与最终整理。",
}


class BusyError(RuntimeError):
    pass


@dataclass
class Job:
    id: str
    kind: str
    title: str
    total: int = 0
    status: str = "queued"
    done: int = 0
    current: str = ""
    message: str = ""
    result: dict[str, Any] | None = None
    error: str = ""
    created_at: float = field(default_factory=time.time)
    started_at: float | None = None
    finished_at: float | None = None
    logs: list[dict[str, Any]] = field(default_factory=list)
    cancel: threading.Event = field(default_factory=threading.Event)
    pause: threading.Event = field(default_factory=threading.Event)

    def log(self, message: str, level: str = "info") -> None:
        self.logs.append({"t": round(time.time(), 3), "level": level, "message": message})
        if len(self.logs) > 600:
            del self.logs[: len(self.logs) - 600]

    def progress(self, done: int, total: int | None = None, current: str = "", message: str = "") -> None:
        self.done = max(0, int(done))
        if total is not None:
            self.total = max(0, int(total))
        if current:
            self.current = current
        if message:
            self.message = message

    def to_dict(self, log_tail: int = 60) -> dict[str, Any]:
        elapsed = (self.finished_at or time.time()) - (self.started_at or self.created_at)
        percent = (self.done / self.total * 100.0) if self.total else (100.0 if self.status == "done" else 0.0)
        return {
            "id": self.id,
            "kind": self.kind,
            "title": self.title,
            "status": self.status,
            "total": self.total,
            "done": self.done,
            "percent": round(min(100.0, percent), 1),
            "current": self.current,
            "message": self.message,
            "result": self.result,
            "error": self.error,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "elapsed": round(elapsed, 1),
            "cancel_requested": self.cancel.is_set(),
            "paused": self.pause.is_set(),
            "logs": self.logs[-log_tail:],
        }


class JobManager:
    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()

    def start(self, kind: str, title: str, total: int, worker: Callable[[Job], Any], exclusive: bool = False) -> Job:
        with self._lock:
            if exclusive:
                for job in self._jobs.values():
                    if job.kind == kind and job.status in ("queued", "running"):
                        raise BusyError("已有同类任务在运行，请等待完成或先取消")
            job = Job(id=uuid.uuid4().hex[:12], kind=kind, title=title, total=total)
            self._jobs[job.id] = job
            self._prune()
        thread = threading.Thread(target=self._run, args=(job, worker), name=f"job-{kind}-{job.id}", daemon=True)
        thread.start()
        return job

    def _run(self, job: Job, worker: Callable[[Job], Any]) -> None:
        job.status = "running"
        job.started_at = time.time()
        try:
            job.result = worker(job)
            if job.cancel.is_set():
                job.status = "cancelled"
                job.message = "任务已取消，已完成的结果已保存"
            else:
                job.status = "done"
                job.message = job.message or "任务完成"
        except InterruptedError:
            job.status = "cancelled"
            job.message = "任务已取消"
        except Exception as exc:  # noqa: BLE001 - surfaced to the UI
            job.status = "error"
            job.error = f"{type(exc).__name__}: {exc}"
            job.log(job.error, "error")
        finally:
            job.finished_at = time.time()
            if job.total and job.done >= job.total and job.status == "done":
                job.done = job.total

    def _prune(self) -> None:
        finished = [j for j in self._jobs.values() if j.status in ("done", "cancelled", "error")]
        finished.sort(key=lambda j: j.finished_at or 0)
        for job in finished[:-20]:
            self._jobs.pop(job.id, None)

    def get(self, job_id: str) -> Job | None:
        return self._jobs.get(job_id)

    def clear_history(self) -> int:
        with self._lock:
            removable = [job_id for job_id, job in self._jobs.items()
                         if job.status not in ("queued", "running")]
            for job_id in removable:
                self._jobs.pop(job_id, None)
        return len(removable)

    def list(self, limit: int = 12) -> list[dict[str, Any]]:
        jobs = sorted(self._jobs.values(), key=lambda j: j.created_at, reverse=True)[:limit]
        return [j.to_dict(log_tail=8) for j in jobs]

    def cancel(self, job_id: str) -> bool:
        job = self._jobs.get(job_id)
        if not job or job.status not in ("queued", "running"):
            return False
        job.cancel.set()
        job.pause.clear()
        job.log("收到取消请求")
        return True

    def pause(self, job_id: str) -> bool:
        job = self._jobs.get(job_id)
        if not job or job.status not in ("queued", "running") or job.kind not in ("model", "classify", "tool"):
            return False
        job.pause.set()
        job.log("任务已暂停")
        return True

    def resume(self, job_id: str) -> bool:
        job = self._jobs.get(job_id)
        if not job or job.status not in ("queued", "running") or job.kind not in ("model", "classify", "tool"):
            return False
        job.pause.clear()
        job.log("任务继续")
        return True


# --------------------------------------------------------------------------
# pipeline
# --------------------------------------------------------------------------

class ClassifyPipeline:
    def __init__(self, store: Store, jobs: JobManager, engine_factory: Callable[..., AudioEngine] = AudioEngine) -> None:
        self.store = store
        self.jobs = jobs
        self.engine_factory = engine_factory

    def start(
        self,
        scope: str = "unanalyzed",
        ids: list[str] | None = None,
        limit: int | None = None,
        mode: str = "standard",
        preset: str | None = None,
        recheck_instrumental: bool = False,
        skip_analyzed: bool = True,
    ) -> Job:
        if mode not in MODE_LABELS:
            raise ValueError(f"未知分类模式: {mode}")
        settings = load_settings(force=True)
        settings["classify"]["mode"] = mode
        if preset:
            apply_preset(settings, preset)
        signature = classify_signature(settings)
        tracks = self.store.tracks_for_scope(scope, ids, limit)
        selected: list[dict[str, Any]] = []
        for track in tracks:
            analysis = self.store.get_analysis(track["id"])
            if analysis and skip_analyzed and analysis.get("signature") == signature:
                if not (recheck_instrumental and analysis.get("instrumental")):
                    continue
            selected.append(track)
        title = f"{MODE_LABELS[mode]} · {len(selected)} 首"
        job = self.jobs.start("classify", title, len(selected), self._worker(settings, selected, mode), exclusive=True)
        job.log(f"模式 {MODE_LABELS[mode]}；预设 {settings['classify'].get('preset')}；签名 {signature}")
        job.log(f"待处理 {len(selected)} 首 / 范围内 {len(tracks)} 首")
        return job

    def _worker(self, settings: dict[str, Any], tracks: list[dict[str, Any]], mode: str) -> Callable[[Job], dict[str, Any]]:
        def work(job: Job) -> dict[str, Any]:
            started = time.time()
            engine: AudioEngine | None = None
            counts: dict[str, int] = {}
            errors: list[str] = []
            processed = 0
            signature = classify_signature(settings)
            for index, track in enumerate(tracks, start=1):
                if job.cancel.is_set():
                    break
                if job.pause.is_set():
                    # Graceful pause: the track currently being analysed finishes first.
                    job.progress(index - 1, len(tracks),
                                 current="等待继续…", message="已暂停")
                    if engine is not None:
                        engine.close()
                        engine = None
                        job.log("已释放识别模型，等待继续")
                    job.log("分类已暂停")
                    while job.pause.is_set():
                        if job.cancel.is_set():
                            break
                        time.sleep(0.3)
                    if job.cancel.is_set():
                        break
                    job.log("继续分类")
                job.progress(index - 1, len(tracks), current=f"{track.get('filename') or track.get('title') or track['path']}")
                try:
                    language, confidence, instrumental, score, reasons, source, windows, elapsed, eng = self._classify_track(
                        track, settings, mode, engine, job
                    )
                    if eng is not None:
                        engine = eng
                    self.store.save_analysis(Analysis(
                        track_id=track["id"],
                        language=language,
                        confidence=confidence,
                        instrumental=instrumental,
                        score=score,
                        source=source,
                        reasons=reasons,
                        windows=windows,
                        engine=engine.backend if engine else "",
                        model=engine.model_name if engine else "",
                        elapsed=elapsed,
                        signature=signature,
                    ))
                    counts[language] = counts.get(language, 0) + 1
                    processed += 1
                except Exception as exc:  # noqa: BLE001 - one bad file must not stop a 10k library
                    message = f"{track['filename']}: {type(exc).__name__}: {exc}"
                    errors.append(message)
                    job.log(message, "warn")
                finally:
                    job.progress(index, len(tracks))
            if engine is not None:
                engine.close()
            result = {
                "processed": processed,
                "errors": len(errors),
                "error_samples": errors[:20],
                "by_language": counts,
                "elapsed": round(time.time() - started, 1),
                "mode": mode,
                "cancelled": job.cancel.is_set(),
            }
            job.progress(processed, len(tracks), current="")
            job.message = f"完成 {processed} 首，失败 {len(errors)} 首，用时 {result['elapsed']}s"
            return result

        return work

    def _classify_track(
        self,
        track: dict[str, Any],
        settings: dict[str, Any],
        mode: str,
        engine: AudioEngine | None,
        job: Job,
    ) -> tuple[str, float, bool, float, list[str], str, list[dict], float, AudioEngine | None]:
        rule = self.store.find_manual_rule(
            str(track.get("artist") or ""), str(track.get("title") or "")
        )
        if rule:
            language = normalize(rule["language"]) if rule["language"] not in ("instrumental", "unknown") else rule["language"]
            instrumental = bool(rule["instrumental"]) or rule["language"] == "instrumental"
            note = str(rule.get("note") or "").strip()
            return (
                language, 1.0, instrumental, 1.0,
                [f"人工分类库精确匹配（歌名+歌手）{('：' + note) if note else ''}"],
                "manual-library", [], 0.0, engine,
            )

        name = classify_name(
            track.get("title") or "",
            track.get("artist") or "",
            track.get("filename") or track.get("path", ""),
            settings,
        )
        reasons = list(name.reasons)
        trusted = (not name.need_audio) and name.confidence >= 0.90 and mode in ("fast", "standard", "strict")
        if mode == "name" or trusted or (mode != "deep" and not name.need_audio and name.confidence >= 0.90):
            language = normalize(name.language) if name.language not in ("instrumental", "unknown") else name.language
            confidence = 0.99 if name.source == "instrumental" else name.confidence
            if mode == "name" and name.need_audio:
                confidence = min(confidence, 0.60)
                reasons.append("仅文件名判断，建议跑标准分析确认")
            return (
                language, confidence, language == "instrumental", 1.0 - confidence,
                reasons, "name", [], 0.0, engine,
            )

        if engine is None:
            engine = self.engine_factory(settings, logger=job.log)
        run_settings = settings
        if mode == "fast":
            run_settings = copy.deepcopy(settings)
            run_settings["classify"]["max_windows"] = 1
            run_settings["classify"]["transcribe_check"] = False
        audio_result = analyze_track(
            track["path"], run_settings, engine,
            mode="deep" if mode == "deep" else "standard",
        )
        decision = decide(audio_result["windows"], float(audio_result["stats"]["duration"]), run_settings, mode)
        language = decision["language"]
        confidence = float(decision["confidence"])
        instrumental = bool(decision["instrumental"])
        reasons.extend(decision["reasons"])

        if not instrumental and name.language == language and name.confidence >= 0.85:
            confidence = min(0.99, confidence + 0.08)
            reasons.insert(0, f"文件名规则一致（{name.source}），置信度 +8%")
        elif not instrumental and name.language != language and name.confidence >= 0.95 and name.source in ("whitelist", "instrumental"):
            language = name.language
            confidence = name.confidence
            reasons.insert(0, f"命中高可信文件名规则（{name.source}），采用文件名判定")
        elif instrumental:
            reasons.insert(0, "音频证据显示为纯音乐/伴奏")
        return (
            language, round(confidence, 4), instrumental, round(float(decision["score"]), 4),
            reasons, "audio", audio_result["windows"], float(audio_result["elapsed"]), engine,
        )




