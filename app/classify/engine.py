"""Whisper backends and audio-window sampling."""
from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Callable

import numpy as np

from ..config import default_models_dir, resolved_models_dir
from ..media import MediaError, decode_audio, ensure_ffmpeg_on_path, ffmpeg_version, find_ffmpeg
from . import scripts


class EngineUnavailable(RuntimeError):
    pass


_HALLUCINATION = re.compile(
    r"(thank you|thanks for watching|subscribe|subtitles? by|amara\.org|"
    r"请不吝点赞|订阅|字幕|明镜与点点|www\.|http)",
    re.IGNORECASE,
)


# --------------------------------------------------------------------------
# environment introspection (never imports torch: cold start stays fast)
# --------------------------------------------------------------------------

def _module_available(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except Exception:
        return False


def _dist_version(name: str) -> str:
    try:
        from importlib.metadata import version
        return version(name)
    except Exception:
        return ""


_GPU_CACHE: dict[str, Any] = {"at": 0.0, "data": {}}
_GPU_LOCK = threading.Lock()


def gpu_info() -> dict[str, Any]:
    with _GPU_LOCK:
        now = time.time()
        if now - float(_GPU_CACHE["at"]) < 60 and _GPU_CACHE["data"]:
            return dict(_GPU_CACHE["data"])
        data: dict[str, Any] = {"available": False, "name": "", "memory": "", "driver": ""}
        try:
            result = subprocess.run(
                ["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=5,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if result.returncode == 0 and result.stdout.strip():
                first = result.stdout.strip().splitlines()[0]
                parts = [p.strip() for p in first.split(",")]
                data.update({
                    "available": True,
                    "name": parts[0] if parts else "",
                    "memory": f"{parts[1]} MB" if len(parts) > 1 else "",
                    "driver": parts[2] if len(parts) > 2 else "",
                })
        except Exception:
            pass
        _GPU_CACHE.update({"at": now, "data": data})
        return dict(data)


def cached_models(settings: dict) -> list[str]:
    names: set[str] = set()
    root = resolved_models_dir(settings)
    for pattern in ("*.pt", "*.bin", "*.safetensors", "model.bin"):
        for path in root.rglob(pattern):
            if path.is_file():
                names.add(path.parent.name if path.name == "model.bin" else path.stem)
    whisper_cache = Path.home() / ".cache" / "whisper"
    if whisper_cache.exists():
        for path in whisper_cache.glob("*.pt"):
            names.add(path.stem)
    return sorted(names)


def engine_status(settings: dict) -> dict[str, Any]:
    whisper_ok = _module_available("whisper")
    faster_ok = _module_available("faster_whisper")
    torch_ok = _module_available("torch")
    model_cfg = settings.get("model", {})
    backend = model_cfg.get("backend", "auto")
    if backend == "auto":
        if whisper_ok:
            resolved = "whisper"
        elif faster_ok:
            resolved = "faster-whisper"
        else:
            resolved = ""
    else:
        resolved = backend
        available = whisper_ok if resolved == "whisper" else faster_ok
        if not available:
            resolved = "whisper" if whisper_ok else ("faster-whisper" if faster_ok else "")
    ffmpeg_ver = ffmpeg_version()
    return {
        "backend": resolved,
        "backend_label": {
            "whisper": "OpenAI Whisper",
            "faster-whisper": "Faster-Whisper",
        }.get(resolved, "未安装"),
        "available": bool(resolved),
        "whisper": {"installed": whisper_ok, "version": _dist_version("openai-whisper")},
        "faster_whisper": {"installed": faster_ok, "version": _dist_version("faster-whisper")},
        "torch": {"installed": torch_ok, "version": _dist_version("torch")},
        "gpu": gpu_info(),
        "ffmpeg": {
            "available": bool(ffmpeg_ver),
            "path": find_ffmpeg() or "",
            "version": ffmpeg_ver,
        },
        "models": cached_models(settings),
        "model": model_cfg.get("name", "small"),
        "device": model_cfg.get("device", "auto"),
        "hint": (
            "未检测到语音模型。请执行：pip install -r requirements-ml.txt"
            if not resolved else ""
        ),
    }


# --------------------------------------------------------------------------
# window planning
# --------------------------------------------------------------------------

def _frame_energy(audio: np.ndarray, sample_rate: int, frame_seconds: float = 0.5) -> np.ndarray:
    hop = max(1, int(sample_rate * frame_seconds))
    count = len(audio) // hop
    if count == 0:
        return np.array([], dtype=np.float64)
    frames = audio[: count * hop].reshape(count, hop).astype(np.float64)
    return np.sqrt(np.mean(frames * frames, axis=1))


def plan_windows(
    audio: np.ndarray,
    sample_rate: int,
    window_seconds: float,
    max_windows: int,
    energy_threshold: float,
    active_ratio_min: float,
    short_seconds: float = 20.0,
) -> tuple[list[dict[str, float]], dict[str, float]]:
    duration = len(audio) / sample_rate
    frame_seconds = 0.5
    rms = _frame_energy(audio, sample_rate, frame_seconds)
    active_ratio = float(np.mean(rms > energy_threshold)) if rms.size else 0.0
    stats = {
        "duration": round(duration, 2),
        "active_ratio": round(active_ratio, 4),
        "mean_energy": round(float(np.mean(rms)) if rms.size else 0.0, 5),
    }
    if duration < 1.0 or rms.size == 0:
        return [], stats
    if duration <= short_seconds:
        max_windows = 1
    window = min(max(5.0, window_seconds), duration)
    if duration <= window * 1.15:
        return ([{"start": 0.0, "duration": round(duration, 3), "energy": stats["mean_energy"]}], stats)
    if active_ratio < active_ratio_min and max_windows > 1:
        # Mostly silence: a single window is enough to support "instrumental".
        middle = max(0.0, (duration - window) / 2)
        return ([{"start": round(middle, 2), "duration": round(window, 2), "energy": stats["mean_energy"]}], stats)

    cumulative = np.concatenate([[0.0], np.cumsum(rms)])

    def mean_energy(start: float) -> float:
        i0 = int(max(0, start / frame_seconds))
        i1 = int(min(len(rms), (start + window) / frame_seconds))
        if i1 <= i0:
            return 0.0
        return float((cumulative[i1] - cumulative[i0]) / (i1 - i0))

    zone_count = max(1, min(max_windows, int(duration // max(8.0, window * 0.5))))
    zone_span = duration / zone_count
    starts: list[float] = []
    for zone in range(zone_count):
        zone_start = zone * zone_span
        zone_end = min(duration, (zone + 1) * zone_span)
        if zone_end - zone_start <= window:
            candidates = [(zone_start + zone_end) / 2 - window / 2]
        else:
            first = zone_start
            last = zone_end - window
            step = max(1.0, min(3.0, (last - first) / 8 or 1.0))
            candidates = [first + i * step for i in range(int((last - first) // step) + 1)]
            if last not in candidates:
                candidates.append(last)
        candidates = [min(max(0.0, c), max(0.0, duration - window)) for c in candidates]
        best = max(candidates, key=mean_energy) if candidates else zone_start
        if all(abs(best - existing) > 2.0 for existing in starts):
            starts.append(best)
    if not starts:
        starts = [0.0]
    windows = [
        {
            "start": round(start, 2),
            "duration": round(min(window, duration - start), 2),
            "energy": round(mean_energy(start), 5),
        }
        for start in starts
    ]
    windows.sort(key=lambda item: item["start"])
    return windows, stats


# --------------------------------------------------------------------------
# engine
# --------------------------------------------------------------------------

class AudioEngine:
    """Lazily loaded Whisper engine producing per-window language evidence."""

    def __init__(self, settings: dict[str, Any], logger: Callable[[str], None] | None = None) -> None:
        self.settings = settings
        self.model_cfg = settings.get("model", {})
        self.log = logger or (lambda _msg: None)
        self._model = None
        self._whisper = None
        self.backend = ""
        self.model_name = self.model_cfg.get("name", "small")
        self.device = "cpu"
        self.fp16 = False
        self.load_error = ""
        self._lock = threading.Lock()

    # ------------------------------------------------------------- loading
    def _resolve_device(self) -> str:
        configured = (self.model_cfg.get("device") or "auto").lower()
        if configured in ("cuda", "cpu"):
            return configured
        try:
            import torch
            return "cuda" if torch.cuda.is_available() else "cpu"
        except Exception:
            return "cpu"

    def load(self) -> None:
        if self._model is not None:
            return
        with self._lock:
            if self._model is not None:
                return
            ensure_ffmpeg_on_path()
            backend = (self.model_cfg.get("backend") or "auto").lower()
            errors: list[str] = []
            candidates = ["whisper", "faster-whisper"] if backend == "auto" else [backend]
            for candidate in candidates:
                try:
                    if candidate == "whisper":
                        self._load_whisper()
                    elif candidate == "faster-whisper":
                        self._load_faster()
                    else:
                        continue
                    self.backend = candidate
                    return
                except Exception as exc:
                    errors.append(f"{candidate}: {exc}")
                    self._model = None
            self.load_error = "；".join(errors) or "没有可用的语音识别后端"
            raise EngineUnavailable(self.load_error)

    def _load_whisper(self) -> None:
        import torch  # noqa: F401
        import whisper

        device = self._resolve_device()
        if device == "cuda":
            try:
                import torch
                if not torch.cuda.is_available():
                    device = "cpu"
            except Exception:
                device = "cpu"
        download_root = str(resolved_models_dir(self.settings))
        self.log(f"加载 Whisper 模型 {self.model_name}（{device}）…")
        model = whisper.load_model(
            self.model_name, device=device, download_root=download_root or None
        )
        self._whisper = whisper
        self._model = model
        self.device = device
        self.fp16 = device == "cuda"
        self.log("Whisper 模型加载完成")

    def _load_faster(self) -> None:
        from faster_whisper import WhisperModel

        configured = (self.model_cfg.get("device") or "auto").lower()
        compute = (self.model_cfg.get("compute_type") or "auto").lower()
        download_root = str(resolved_models_dir(self.settings))
        attempts: list[tuple[str, str]] = []
        if configured == "cpu":
            attempts.append(("cpu", "int8" if compute == "auto" else compute))
        elif configured == "cuda":
            attempts.append(("cuda", "float16" if compute == "auto" else compute))
            attempts.append(("cpu", "int8"))
        else:
            attempts.append(("cuda", "float16" if compute == "auto" else compute))
            attempts.append(("cpu", "int8"))
        last_error = ""
        for device, compute_type in attempts:
            try:
                self.log(f"加载 Faster-Whisper 模型 {self.model_name}（{device}/{compute_type}）…")
                model = WhisperModel(
                    self.model_name,
                    device=device,
                    compute_type=compute_type,
                    download_root=download_root or None,
                )
                self._model = model
                self.device = device
                self.fp16 = device == "cuda"
                return
            except Exception as exc:
                last_error = str(exc)
                continue
        raise RuntimeError(last_error or "Faster-Whisper 加载失败")

    # -------------------------------------------------------------- probing
    def probe(self, audio: np.ndarray, transcribe: bool = True) -> dict[str, Any]:
        self.load()
        started = time.time()
        if self.backend == "whisper":
            evidence = self._probe_whisper(audio, transcribe)
        else:
            evidence = self._probe_faster(audio, transcribe)
        evidence["elapsed"] = round(time.time() - started, 3)
        evidence["engine"] = self.backend
        evidence["model"] = self.model_name
        return evidence

    def _probe_whisper(self, audio: np.ndarray, transcribe: bool) -> dict[str, Any]:
        whisper = self._whisper
        model = self._model
        padded = whisper.pad_or_trim(audio.astype(np.float32))
        mel = whisper.log_mel_spectrogram(padded, n_mels=model.dims.n_mels).to(model.device)
        _, probs = model.detect_language(mel)
        top = max(probs, key=probs.get)
        confidence = float(probs[top])
        text = ""
        no_speech: float | None = None
        if transcribe:
            result = model.transcribe(
                padded,
                language=top,
                task="transcribe",
                fp16=self.fp16,
                without_timestamps=True,
                condition_on_previous_text=False,
                # 歌曲/无人声音乐上 beam search 容易陷入长 hallucination，
                # 这里用贪心解码并收紧阈值，保证单窗耗时有上界。
                beam_size=1,
                best_of=1,
                no_speech_threshold=0.6,
                logprob_threshold=-1.0,
                compression_ratio_threshold=2.4,
                temperature=(0.0, 0.2),
                verbose=None,
            )
            text = (result.get("text") or "").strip()
            segments = result.get("segments") or []
            if segments:
                total = sum(max(0.01, float(s.get("end", 0)) - float(s.get("start", 0))) for s in segments)
                no_speech = sum(
                    float(s.get("no_speech_prob", 0))
                    * max(0.01, float(s.get("end", 0)) - float(s.get("start", 0)))
                    for s in segments
                ) / total if total else float(segments[0].get("no_speech_prob", 0))
            else:
                no_speech = 1.0
        return {
            "language": top,
            "confidence": round(confidence, 4),
            "probs": {key: round(float(value), 5) for key, value in probs.items()},
            "text": text[:200],
            "no_speech": round(no_speech, 4) if no_speech is not None else None,
        }

    def _probe_faster(self, audio: np.ndarray, transcribe: bool) -> dict[str, Any]:
        model = self._model
        text = ""
        no_speech: float | None = None
        if not transcribe:
            try:
                language, probability = model.detect_language(audio=audio.astype(np.float32))
                return {
                    "language": language,
                    "confidence": round(float(probability), 4),
                    "probs": {language: round(float(probability), 5)},
                    "text": "",
                    "no_speech": None,
                }
            except Exception:
                pass
        segments, info = model.transcribe(
            audio.astype(np.float32),
            language=None,
            task="transcribe",
            beam_size=1,
            best_of=1,
            temperature=0.0,
            vad_filter=False,
            without_timestamps=True,
            condition_on_previous_text=False,
        )
        segment_list = list(segments)
        text = "".join(getattr(segment, "text", "") for segment in segment_list).strip()
        if segment_list:
            total = sum(
                max(0.01, float(getattr(s, "end", 0)) - float(getattr(s, "start", 0)))
                for s in segment_list
            )
            no_speech = sum(
                float(getattr(s, "no_speech_prob", 0))
                * max(0.01, float(getattr(s, "end", 0)) - float(getattr(s, "start", 0)))
                for s in segment_list
            ) / total if total else float(getattr(segment_list[0], "no_speech_prob", 0))
        else:
            no_speech = 1.0
        return {
            "language": info.language,
            "confidence": round(float(info.language_probability or 0), 4),
            "probs": {info.language: round(float(info.language_probability or 0), 5)},
            "text": text[:200],
            "no_speech": round(no_speech, 4) if no_speech is not None else None,
        }

    def close(self) -> None:
        self._model = None
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:
            pass


# --------------------------------------------------------------------------
# track analysis
# --------------------------------------------------------------------------

def meaningful_text(text: str, min_chars: int = 2) -> bool:
    cleaned = (text or "").strip()
    if _HALLUCINATION.search(cleaned):
        return False
    letters = [ch for ch in cleaned if ch.isalnum()]
    return len(letters) >= min_chars


def analyze_track(
    path: str,
    settings: dict[str, Any],
    engine: AudioEngine,
    mode: str = "standard",
    cancel=None,
    on_window: Callable[[int, int, float], None] | None = None,
) -> dict[str, Any]:
    cfg = settings.get("classify", {})
    thresholds = cfg.get("thresholds", {})
    started = time.time()
    audio = decode_audio(path)
    if audio.size == 0:
        raise MediaError("空音频")
    sample_rate = 16000
    deep = mode == "deep"
    if deep:
        key = "max_windows_deep"
    elif mode == "strict":
        key = "max_windows_strict"
    else:
        key = "max_windows"
    max_windows = int(cfg.get(key, 10 if deep else 6))
    windows, stats = plan_windows(
        audio,
        sample_rate,
        float(cfg.get("window_seconds", 30)),
        max_windows,
        float(cfg.get("energy_threshold", 0.005)),
        float(cfg.get("active_ratio_min", 0.15)),
        float(thresholds.get("short_track_seconds", 20)),
    )
    transcribe = bool(cfg.get("transcribe_check", True))
    results: list[dict[str, Any]] = []
    for index, window in enumerate(windows):
        if cancel is not None and cancel.is_set():
            raise InterruptedError("已取消")
        start = float(window["start"])
        clip = audio[int(start * sample_rate): int((start + window["duration"]) * sample_rate)]
        if clip.size < sample_rate // 2:
            continue
        if on_window:
            on_window(index, len(windows), start)
        try:
            evidence = engine.probe(clip, transcribe=transcribe)
        except Exception as exc:
            results.append({
                "start": round(start, 2),
                "duration": window["duration"],
                "language": "unknown",
                "confidence": 0.0,
                "energy": window["energy"],
                "text": "",
                "no_speech": None,
                "error": str(exc)[:200],
            })
            continue
        results.append({
            "start": round(start, 2),
            "duration": window["duration"],
            "language": evidence.get("language", "unknown"),
            "confidence": float(evidence.get("confidence") or 0),
            "energy": window["energy"],
            "text": evidence.get("text", ""),
            "no_speech": evidence.get("no_speech"),
        })
    if not results:
        raise MediaError("没有可分析的音频窗口")
    if all(result.get("error") for result in results):
        raise RuntimeError(f"音频分析失败：{results[0]['error']}")
    return {
        "windows": results,
        "stats": stats,
        "elapsed": round(time.time() - started, 2),
        "engine": engine.backend,
        "model": engine.model_name,
        "device": engine.device,
    }
