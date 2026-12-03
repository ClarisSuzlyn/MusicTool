"""Application configuration, defaults and on-disk locations.

The app keeps user data outside of the source tree (``%APPDATA%\\MusicTool``)
so that a packaged build never tries to write into ``sys._MEIPASS``.
Set ``MUSICTOOL_HOME`` to override the location (used by tests and demos).
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import sys
import threading
from pathlib import Path
from typing import Any

APP_NAME = "MusicTool"
APP_VERSION = "3.0.0"
BASE_DIR = Path(sys._MEIPASS) if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent
WEB_DIR = BASE_DIR / "web"
TOOLS_DIR = BASE_DIR / "tools"
LEGACY_DIR = BASE_DIR / "legacy"


def app_home() -> Path:
    raw = os.environ.get("MUSICTOOL_HOME", "").strip()
    if raw:
        home = Path(raw).expanduser()
    else:
        base = os.environ.get("APPDATA")
        home = Path(base) / APP_NAME if base else Path.home() / ".musictool"
    home.mkdir(parents=True, exist_ok=True)
    return home


def user_tools_dir() -> Path:
    """Writable tools directory for downloaded upstream binaries."""
    path = app_home() / "tools"
    path.mkdir(parents=True, exist_ok=True)
    return path


def settings_path() -> Path:
    return app_home() / "settings.yaml"


def database_path() -> Path:
    return app_home() / "library.db"


def cache_dir() -> Path:
    path = app_home() / "cache"
    path.mkdir(parents=True, exist_ok=True)
    return path


def covers_dir() -> Path:
    path = cache_dir() / "covers"
    path.mkdir(parents=True, exist_ok=True)
    return path


def default_models_dir() -> Path:
    path = app_home() / "models"
    path.mkdir(parents=True, exist_ok=True)
    return path


SUPPORTED_EXTENSIONS = [
    ".mp3", ".flac", ".wav", ".ape", ".ogg", ".oga", ".m4a", ".aac",
    ".wma", ".opus", ".aiff", ".aif", ".dsf", ".dff", ".mpc", ".wv",
]

DEFAULT_THRESHOLDS: dict[str, float] = {
    # Score above which a track is considered instrumental (0..1).
    "instrumental": 0.55,
    # Minimum aggregated confidence before a language label is trusted.
    "language_confidence": 0.50,
    # Minimum share of windows that must agree on the winning language.
    "agreement": 0.50,
    # Minimum probability gap between the first and second language.
    "margin": 0.06,
    # A window counts as "vocal" when no_speech_prob is below this value.
    "vocal_no_speech": 0.60,
    # ... and the decoded text has at least this many non-space characters.
    "min_vocal_chars": 2,
    # Tracks shorter than this rely on a single window and are capped.
    "short_track_seconds": 20.0,
    # Whisper languages that mostly appear as hallucinations on music.
    "blacklist_trust": 0.80,
    # Minimum confidence for mapping a "secondary" language to 其他.
    "other_min_confidence": 0.60,
}

# Ready-made operating points.  ``legacy`` mirrors the old config.yaml so
# existing users can reproduce their earlier behaviour.
PRESETS: dict[str, dict[str, float]] = {
    "balanced": dict(DEFAULT_THRESHOLDS),
    "precision": {
        **DEFAULT_THRESHOLDS,
        "instrumental": 0.66,
        "language_confidence": 0.58,
        "agreement": 0.55,
        "margin": 0.08,
    },
    "recall": {
        **DEFAULT_THRESHOLDS,
        "instrumental": 0.46,
        "language_confidence": 0.44,
        "agreement": 0.40,
        "margin": 0.04,
    },
    "legacy": {
        **DEFAULT_THRESHOLDS,
        "instrumental": 0.60,
        "language_confidence": 0.55,
        "agreement": 0.45,
        "margin": 0.05,
    },
}

_OLD_WHITELIST = [
    "义勇军进行曲", "光荣啊中国共青团", "我们是共产主义接班人", "国际歌",
    "中国人民解放军军歌", "三大纪律八项注意", "强军战歌", "我们从古田再出发",
    "我是一个兵", "人民海军向前进", "我爱祖国的蓝天", "第二炮兵进行曲",
    "武警之歌", "抗日军政大学校歌", "东方红", "没有共产党就没有新中国",
    "八月桂花遍地开", "大刀进行曲", "游击队歌", "保卫黄河", "团结就是力量",
    "延安颂", "南泥湾", "歌唱二小放牛郎", "中国人民志愿军战歌", "英雄赞歌",
    "我的祖国", "歌唱祖国", "我和我的祖国", "我爱你中国", "今天是你的生日中国",
    "长江之歌", "长城长", "爱我中华", "我的中国心", "春天的故事", "走进新时代",
    "唱支山歌给党听", "江山", "不忘初心", "万疆", "为了谁", "小白杨",
    "十五的月亮", "咱当兵的人",
]

_OLD_FUZZY = [
    "国歌", "义勇军", "解放军", "军歌", "强军", "武警", "志愿军", "八路军",
    "新四军", "红军", "长征", "抗战", "抗美援朝", "少先队", "共青团", "团歌",
    "队歌", "红歌", "祖国", "建党", "人民军队", "古田", "三大纪律",
]

_OLD_INSTRUMENTAL = [
    "(BGM)", "[BGM]", "（BGM）", "(伴奏)", "[伴奏]", "（伴奏）",
    "(Instrumental)", "[Instrumental]", "（Instrumental）",
]

DEFAULT_SETTINGS: dict[str, Any] = {
    "version": 3,
    "library": {
        "paths": [],
        "recursive": True,
        "extensions": list(SUPPORTED_EXTENSIONS),
        "exclude_dirs": ["$RECYCLE.BIN", "System Volume Information", ".git"],
    },
    "output": {
        "root": "",
        "layout": "language",          # language | language_artist | flat
        "filename_template": "{artist} - {title}",
        "split_limit": 0,              # 0 = off, otherwise tracks per sub folder
        "action": "copy",              # copy | move
    },
    "model": {
        "backend": "auto",             # auto | whisper | faster-whisper
        "name": "small",
        "device": "auto",              # auto | cuda | cpu
        "compute_type": "auto",        # faster-whisper only
        "models_dir": "",
    },
    "classify": {
        "mode": "standard",            # name | fast | standard | strict | deep
        "preset": "balanced",
        "window_seconds": 30.0,
        "max_windows": 4,
        "max_windows_strict": 6,
        "max_windows_deep": 10,
        "window_policy": 1,
        "energy_threshold": 0.005,
        "active_ratio_min": 0.15,
        "transcribe_check": True,
        "skip_analyzed": True,
        "recheck_instrumental": True,
        "thresholds": dict(DEFAULT_THRESHOLDS),
        "main_langs": ["zh", "ja", "ko", "en"],
        "other_langs": ["vi", "fr", "la", "es", "ru", "de", "it", "pt"],
        "blacklist": ["km", "sn", "jw", "si", "br", "nn", "su", "yo", "so"],
        "whitelist": list(_OLD_WHITELIST),
        "fuzzy_keywords": list(_OLD_FUZZY),
        "instrumental_keywords": list(_OLD_INSTRUMENTAL),
    },
    "tools": {
        "kugo_converter_path": "",
        "kugou_exporter_path": "",
        "gomusic_url": "https://music.unmeta.cn",
    },
    "ui": {
        "theme": "aurora",
        "reduce_motion": False,
    },
}

_LOCK = threading.RLock()
_CACHE: dict[str, Any] | None = None
_CACHE_MTIME: float | None = None


def deep_merge(base: dict, patch: dict) -> dict:
    result = copy.deepcopy(base)
    for key, value in (patch or {}).items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def _legacy_settings() -> dict:
    """Best-effort import of the pre-3.0 config.yaml (kept in legacy/)."""
    path = LEGACY_DIR / "config.yaml"
    if not path.exists():
        return {}
    try:
        import yaml  # type: ignore
        with path.open("r", encoding="utf-8") as fh:
            old = yaml.safe_load(fh) or {}
    except Exception:
        return {}
    patch: dict[str, Any] = {}
    music_dir = old.get("last_source_music_dir")
    if music_dir:
        patch.setdefault("library", {})["paths"] = [music_dir]
    out = old.get("general_trans_output_dir") or old.get("last_decode_output_dir")
    if out:
        patch.setdefault("output", {})["root"] = out
    model = old.get("classify") or {}
    if model.get("model"):
        patch.setdefault("model", {})["name"] = model["model"]
    if model.get("device"):
        patch.setdefault("model", {})["device"] = model["device"]
    whitelist = old.get("whitelist") or {}
    classify_patch: dict[str, Any] = {}
    if whitelist.get("exact_songs"):
        classify_patch["whitelist"] = whitelist["exact_songs"]
    if whitelist.get("fuzzy_keywords"):
        classify_patch["fuzzy_keywords"] = whitelist["fuzzy_keywords"]
    if old.get("instrumental_keywords"):
        classify_patch["instrumental_keywords"] = old["instrumental_keywords"]
    if old.get("split_file_limit"):
        patch.setdefault("output", {})["split_limit"] = int(old["split_file_limit"])
    if classify_patch:
        patch["classify"] = classify_patch
    return patch


def load_settings(force: bool = False) -> dict:
    global _CACHE, _CACHE_MTIME
    path = settings_path()
    with _LOCK:
        mtime = path.stat().st_mtime if path.exists() else None
        if _CACHE is not None and not force and mtime == _CACHE_MTIME:
            return copy.deepcopy(_CACHE)
        if path.exists():
            try:
                import yaml  # type: ignore
                with path.open("r", encoding="utf-8") as fh:
                    stored = yaml.safe_load(fh) or {}
            except Exception:
                stored = {}
            settings = deep_merge(DEFAULT_SETTINGS, stored)
        else:
            settings = deep_merge(DEFAULT_SETTINGS, _legacy_settings())
            save_settings(settings)
        # v3.7 分类窗口策略：标准 4 / 严格 6 / 深度 10，仍可在设置里改。
        # 只迁移一次，之后尊重用户自定义值。
        classify_settings = settings.setdefault("classify", {})
        if int(classify_settings.get("window_policy") or 1) < 3:
            classify_settings["max_windows"] = 4
            classify_settings["max_windows_strict"] = 6
            classify_settings["max_windows_deep"] = 10
            classify_settings["window_policy"] = 3
            save_settings(settings)
        _CACHE = settings
        _CACHE_MTIME = path.stat().st_mtime if path.exists() else None
        return copy.deepcopy(settings)


def save_settings(settings: dict) -> dict:
    global _CACHE, _CACHE_MTIME
    with _LOCK:
        merged = deep_merge(DEFAULT_SETTINGS, settings or {})
        path = settings_path()
        tmp = path.with_suffix(".yaml.tmp")
        try:
            import yaml  # type: ignore
            text = yaml.safe_dump(merged, allow_unicode=True, sort_keys=False)
        except Exception:
            text = json.dumps(merged, ensure_ascii=False, indent=2)
            tmp = path.with_suffix(".json.tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
        _CACHE = merged
        _CACHE_MTIME = path.stat().st_mtime
        return copy.deepcopy(merged)


def apply_preset(settings: dict, preset: str) -> dict:
    thresholds = PRESETS.get(preset)
    if thresholds:
        settings.setdefault("classify", {})["thresholds"] = dict(thresholds)
        settings["classify"]["preset"] = preset
    return settings


def _signature_payload(settings: dict) -> dict:
    classify = settings.get("classify", {})
    return {
        "mode": classify.get("mode"),
        "window_seconds": classify.get("window_seconds"),
        "max_windows": classify.get("max_windows"),
        "max_windows_strict": classify.get("max_windows_strict"),
        "max_windows_deep": classify.get("max_windows_deep"),
        "thresholds": classify.get("thresholds"),
        "main_langs": classify.get("main_langs"),
        "other_langs": classify.get("other_langs"),
        "blacklist": classify.get("blacklist"),
        "whitelist": classify.get("whitelist"),
        "fuzzy_keywords": classify.get("fuzzy_keywords"),
        "instrumental_keywords": classify.get("instrumental_keywords"),
        "model": settings.get("model"),
    }


def classify_signature(settings: dict) -> str:
    raw = json.dumps(_signature_payload(settings), ensure_ascii=False, sort_keys=True)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def output_root(settings: dict) -> Path:
    raw = (settings.get("output") or {}).get("root")
    if raw:
        path = Path(raw).expanduser()
    else:
        path = app_home() / "organized"
    path.mkdir(parents=True, exist_ok=True)
    return path


def resolved_models_dir(settings: dict) -> Path:
    raw = (settings.get("model") or {}).get("models_dir")
    if raw:
        path = Path(raw).expanduser()
        path.mkdir(parents=True, exist_ok=True)
        return path
    return default_models_dir()


def invalidate_cache() -> None:
    global _CACHE, _CACHE_MTIME
    with _LOCK:
        _CACHE = None
        _CACHE_MTIME = None



