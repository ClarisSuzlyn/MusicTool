"""Whisper model catalog and on-demand download.

Downloads are streamed with a progress callback so the UI can show bytes,
speed and an ETA.  Incomplete files are kept as ``*.part`` and resumed with a
Range request; cancelling removes the partial file.
"""
from __future__ import annotations

import os
import time
import urllib.request
from pathlib import Path
from typing import Any, Callable

from ..config import default_models_dir

# Approximate sizes of the official OpenAI Whisper checkpoints.  They are only
# used for the "need to download ~X MB" hint; the real size is reported by the
# downloader if it differs.
CATALOG: list[dict[str, Any]] = [
    {"name": "tiny", "label": "tiny · 最快", "size_mb": 75},
    {"name": "base", "label": "base · 轻量", "size_mb": 145},
    {"name": "small", "label": "small · 推荐", "size_mb": 466},
    {"name": "medium", "label": "medium · 更准", "size_mb": 1500},
    {"name": "large-v3", "label": "large-v3 · 最准", "size_mb": 3100},
]


def _whisper_cache() -> Path:
    return Path(os.environ.get("XDG_CACHE_HOME") or (Path.home() / ".cache")) / "whisper"


def _candidate_files(name: str) -> list[Path]:
    roots = [Path(default_models_dir()), _whisper_cache()]
    files: list[Path] = []
    for root in roots:
        files.extend([root / f"{name}.pt", root / f"{name}.bin"])
    return files


def _expected_bytes(name: str) -> int:
    item = next((item for item in CATALOG if item["name"] == name), None)
    return int((item["size_mb"] if item else 500) * 1024 * 1024)


def is_downloaded(name: str) -> bool:
    minimum = int(_expected_bytes(name) * 0.8)
    return any(path.is_file() and path.stat().st_size >= minimum for path in _candidate_files(name))


def catalog() -> list[dict[str, Any]]:
    items = []
    for item in CATALOG:
        entry = dict(item)
        entry["downloaded"] = is_downloaded(item["name"])
        items.append(entry)
    return items


def partial_path(settings: dict[str, Any], name: str) -> Path:
    models_dir = Path(settings.get("model", {}).get("models_dir") or default_models_dir())
    return models_dir / f"{name}.pt.part"


def remove_partial(settings: dict[str, Any], name: str) -> bool:
    path = partial_path(settings, name)
    try:
        path.unlink()
        return True
    except FileNotFoundError:
        return False
    except OSError:
        return False


def _model_url(name: str) -> str:
    import whisper  # type: ignore

    for url in getattr(whisper, "_MODELS", {}).values():
        if str(url).endswith(f"/{name}.pt"):
            return str(url)
    raise RuntimeError(f"找不到 Whisper 模型 {name} 的官方下载地址")


def _human_rate(bytes_per_second: float) -> str:
    if bytes_per_second >= 1024 * 1024:
        return f"{bytes_per_second / 1024 / 1024:.1f} MB/s"
    return f"{bytes_per_second / 1024:.0f} KB/s"


def _eta_text(seconds: float) -> str:
    if seconds <= 0:
        return "计算中"
    if seconds < 60:
        return f"约 {max(1, int(seconds))} 秒"
    if seconds < 3600:
        return f"约 {int(seconds // 60)} 分 {int(seconds % 60)} 秒"
    return f"约 {seconds / 3600:.1f} 小时"


def download(
    settings: dict[str, Any],
    name: str,
    log: Callable[[str], None],
    progress: Callable[[int, int, str], None] | None = None,
    cancel: Any = None,
    pause: Any = None,
) -> dict[str, Any]:
    """Download one model with progress/ETA.  Blocking; call from a Job."""
    if name not in {item["name"] for item in CATALOG}:
        raise ValueError(f"未知模型：{name}")
    if is_downloaded(name):
        if progress:
            progress(100, 100, "模型已缓存")
        return {"model": name, "downloaded": True, "skipped": True}
    try:
        import whisper  # type: ignore
    except ImportError as exc:  # pragma: no cover - depends on optional extra
        raise RuntimeError("未安装 openai-whisper，请先执行 pip install -r requirements-ml.txt") from exc

    models_dir = Path(settings.get("model", {}).get("models_dir") or default_models_dir())
    models_dir.mkdir(parents=True, exist_ok=True)
    target = models_dir / f"{name}.pt"
    part = partial_path(settings, name)
    # Older whisper downloads could leave a truncated .pt when interrupted;
    # treat it as a resumable partial instead of a finished model.
    if target.exists() and not is_downloaded(name) and not part.exists():
        try:
            target.rename(part)
        except OSError:
            pass
    expected_mb = next(item["size_mb"] for item in CATALOG if item["name"] == name)
    log(f"开始下载 Whisper 模型 {name}（约 {expected_mb} MB，可断点续传）")

    url = _model_url(name)
    offset = part.stat().st_size if part.exists() else 0
    request = urllib.request.Request(url, headers={"User-Agent": "MusicTool/3.0"})
    if offset:
        request.add_header("Range", f"bytes={offset}-")
    started = time.monotonic()
    downloaded = offset
    total = offset + expected_mb * 1024 * 1024
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            status = getattr(response, "status", 200)
            if offset and status != 206:
                # Server ignored Range; restart from zero.
                offset = 0
                downloaded = 0
                part.write_bytes(b"")
            length = response.headers.get("Content-Length")
            if length and str(length).isdigit():
                total = (offset if status == 206 else 0) + int(length)
            mode = "ab" if offset else "wb"
            last_report = 0.0
            with part.open(mode) as handle:
                while True:
                    if cancel is not None and cancel.is_set():
                        raise InterruptedError("已取消下载")
                    while pause is not None and pause.is_set():
                        if cancel is not None and cancel.is_set():
                            raise InterruptedError("已取消下载")
                        time.sleep(0.2)
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    handle.write(chunk)
                    downloaded += len(chunk)
                    now = time.monotonic()
                    if progress and (now - last_report >= 0.4 or downloaded >= total):
                        last_report = now
                        elapsed = max(0.001, now - started)
                        speed = (downloaded - offset) / elapsed
                        remaining = max(0, total - downloaded) / speed if speed > 0 else 0
                        percent = 0 if total <= 0 else min(99, max(1, int(downloaded * 100 / total)))
                        detail = f"{downloaded / 1024 / 1024:.0f} / {total / 1024 / 1024:.0f} MB · {_human_rate(speed)} · 剩余 {_eta_text(remaining)}"
                        progress(percent, 100, detail)
                        if downloaded // (100 * 1024 * 1024) != (downloaded - len(chunk)) // (100 * 1024 * 1024):
                            log(detail)
        if total > 0 and downloaded < total:
            raise RuntimeError(f"下载不完整：{downloaded} / {total} 字节")
        os.replace(part, target)
        if not target.is_file() or target.stat().st_size < 1024 * 1024:
            raise RuntimeError("下载结束但模型文件不完整，请重试")
        if progress:
            progress(100, 100, f"下载完成 · {target.stat().st_size / 1024 / 1024:.0f} MB")
        log(f"模型 {name} 下载完成：{target}")
        return {"model": name, "downloaded": True, "path": str(target)}
    except InterruptedError:
        try:
            part.unlink()
        except OSError:
            pass
        log("模型下载已取消，未完成的临时文件已清理")
        raise
    except Exception:
        # Keep the partial file for a future resume unless the user cancelled.
        raise



