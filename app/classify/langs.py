"""Language codes used across the app and their display names."""
from __future__ import annotations

MAIN_LANGUAGES: dict[str, str] = {
    "zh": "中文",
    "ja": "日语",
    "ko": "韩语",
    "en": "英语",
}

LANGUAGE_DISPLAY = {
    **MAIN_LANGUAGES,
    "other": "其他语种",
    "instrumental": "纯音乐",
    "unknown": "未识别",
}

LANGUAGE_ORDER = ["zh", "ja", "ko", "en", "other", "instrumental", "unknown"]

# Whisper language code -> our coarse category.
_SECONDARY = {"yue", "wuu", "nan", "hak", "cmn"}


def display(code: str) -> str:
    return LANGUAGE_DISPLAY.get(code or "unknown", code or "未知")


def normalize(code: str | None) -> str:
    """Map a raw Whisper language code onto the app's categories."""
    raw = (code or "").lower().strip()
    if not raw:
        return "unknown"
    if raw in MAIN_LANGUAGES:
        return raw
    if raw in ("instrumental", "unknown", "other"):
        return raw
    if raw in _SECONDARY:
        return "zh"
    return "other"


def is_main(code: str) -> bool:
    return code in MAIN_LANGUAGES
