"""ffmpeg helpers: locating the binary, decoding audio for analysis."""
from __future__ import annotations

import os
import shutil
import subprocess
import threading
from pathlib import Path

from .config import TOOLS_DIR

_FFMPEG: str | None = None
_VERSION: str | None = None
_LOCK = threading.RLock()


class MediaError(RuntimeError):
    pass


def _no_window() -> int:
    if os.name == "nt":
        return getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    return 0


def ffmpeg_candidates() -> list[Path]:
    raw = os.environ.get("MUSICTOOL_FFMPEG", "").strip()
    candidates = []
    if raw:
        candidates.append(Path(raw))
    candidates.extend([
        TOOLS_DIR / "ffmpeg.exe",
        TOOLS_DIR / "ffmpeg" / "ffmpeg.exe",
        TOOLS_DIR / "ffmpeg" / "bin" / "ffmpeg.exe",
    ])
    return candidates


def find_ffmpeg() -> str | None:
    global _FFMPEG
    with _LOCK:
        if _FFMPEG and Path(_FFMPEG).exists():
            return _FFMPEG
        for candidate in ffmpeg_candidates():
            if candidate.exists():
                _FFMPEG = str(candidate)
                return _FFMPEG
        found = shutil.which("ffmpeg")
        _FFMPEG = found
        return found


def ffmpeg_version() -> str:
    global _VERSION
    with _LOCK:
        if _VERSION is not None:
            return _VERSION
        exe = find_ffmpeg()
        if not exe:
            _VERSION = ""
            return ""
        try:
            result = subprocess.run(
                [exe, "-version"], capture_output=True, text=True,
                timeout=10, creationflags=_no_window(),
            )
            first = (result.stdout or "").splitlines()
            _VERSION = first[0].strip() if first else ""
        except Exception:
            _VERSION = ""
        return _VERSION


def ffmpeg_available() -> bool:
    return bool(find_ffmpeg())


def decode_audio(path: str, sample_rate: int = 16000, max_seconds: float | None = None):
    """Decode any supported file to mono float32 at ``sample_rate``."""
    import numpy as np

    exe = find_ffmpeg()
    if not exe:
        raise MediaError("未找到 ffmpeg，无法解码音频。请将 ffmpeg.exe 放入 tools 目录。")
    cmd = [
        exe, "-hide_banner", "-v", "error", "-nostdin", "-i", str(path),
        "-vn", "-f", "f32le", "-ac", "1", "-ar", str(sample_rate), "pipe:1",
    ]
    if max_seconds:
        cmd = cmd[:-1] + ["-t", str(max_seconds), "pipe:1"]
    try:
        proc = subprocess.run(
            cmd, capture_output=True, timeout=300, creationflags=_no_window(),
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise MediaError("音频解码超时") from exc
    if proc.returncode != 0 or not proc.stdout:
        detail = (proc.stderr or b"").decode("utf-8", "replace").strip()
        raise MediaError(detail or "ffmpeg 解码失败")
    audio = np.frombuffer(proc.stdout, dtype=np.float32).copy()
    if audio.size == 0:
        raise MediaError("音频为空")
    return audio


def run_ffmpeg(args: list[str], timeout: int = 3600) -> subprocess.Popen:
    exe = find_ffmpeg()
    if not exe:
        raise MediaError("未找到 ffmpeg")
    return subprocess.Popen(
        [exe, "-hide_banner", "-nostdin", "-y", *args],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        creationflags=_no_window(),
    )


# Place ffmpeg on PATH for libraries (openai-whisper, faster-whisper) that
# shell out to it.
def ensure_ffmpeg_on_path() -> None:
    exe = find_ffmpeg()
    if not exe:
        return
    folder = str(Path(exe).parent)
    parts = os.environ.get("PATH", "").split(os.pathsep)
    if folder not in parts:
        os.environ["PATH"] = folder + os.pathsep + os.environ.get("PATH", "")
