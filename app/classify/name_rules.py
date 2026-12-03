"""Filename/ID3 based language hints.

These rules are intentionally cheap and explainable.  They never *decide*
alone for ambiguous scripts (Chinese/English names); the pipeline uses
``need_audio`` to decide whether Whisper should listen to the file.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any

from ..models import NameResult
from . import scripts
from .langs import display

_FUZZY_MIN = 3
_INSTRUMENTAL_RE = re.compile(
    r"(?:^|[\s._\-\[\(（【])(bgm|instrumental|inst\.?|off\s*vocal|karaoke|伴奏|纯音乐|配乐|伴唱)(?:$|[\s._\-)\]）】])",
    re.IGNORECASE,
)

_NON_ENGLISH_STOPWORDS = {
    "es": {"el", "la", "los", "las", "de", "que", "por", "para", "mi", "amor", "corazon", "corazón", "vida"},
    "fr": {"le", "la", "les", "des", "une", "et", "je", "tu", "mon", "amour", "vie", "toi"},
    "de": {"der", "die", "das", "und", "ich", "du", "mein", "liebe", "nacht"},
    "it": {"il", "di", "che", "amore", "vita", "notte", "mia"},
    "pt": {"o", "a", "os", "as", "de", "que", "por", "para", "meu", "amor", "vida"},
}


def normalize_key(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text or "").lower()
    return "".join(ch for ch in normalized if ch.isalnum())


def _clean_for_display(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text or "")).strip()


def match_whitelist(title: str, filename: str, whitelist: list[str]) -> tuple[str, float]:
    title_key = normalize_key(title)
    file_key = normalize_key(filename)
    best = ("", 0.0)
    for entry in whitelist:
        entry_key = normalize_key(entry)
        if not entry_key:
            continue
        if title_key and entry_key == title_key:
            score = 0.995
        elif title_key and len(entry_key) >= _FUZZY_MIN and entry_key in title_key:
            score = 0.97
        elif file_key and len(entry_key) >= _FUZZY_MIN and entry_key in file_key:
            score = 0.95
        else:
            continue
        if score > best[1]:
            best = (entry, score)
    return best


def match_keywords(text: str, keywords: list[str]) -> str:
    haystack = (text or "").lower()
    for keyword in keywords:
        if not keyword:
            continue
        if keyword.lower() in haystack:
            return keyword
    return ""


def detect_instrumental_tag(*parts: str, keywords: list[str]) -> str:
    haystack = " ".join(p for p in parts if p)
    for keyword in keywords:
        if keyword and keyword.lower() in haystack.lower():
            return keyword
    # 中文标题常见「（原声带BGM）」这类紧贴汉字的写法，\b 边界匹配不到。
    if re.search(r"bgm", haystack, re.IGNORECASE):
        return "BGM"
    match = _INSTRUMENTAL_RE.search(haystack)
    return match.group(1) if match else ""


def _latin_language_hint(text: str) -> tuple[str, str]:
    words = set(re.findall(r"[a-zà-ÿ]+", unicodedata.normalize("NFC", text).lower()))
    for code, stopwords in _NON_ENGLISH_STOPWORDS.items():
        hits = words & stopwords
        if len(hits) >= 2 and "the" not in words and "you" not in words:
            return code, f"拉丁字母命中{code}常用词：{', '.join(sorted(hits)[:3])}"
    return "", ""


def classify_name(
    title: str,
    artist: str,
    filename: str,
    settings: dict[str, Any],
) -> NameResult:
    cfg = settings.get("classify", {})
    title = _clean_for_display(title)
    artist = _clean_for_display(artist)
    filename = _clean_for_display(filename)
    result = NameResult()
    reasons: list[str] = []

    # 1) User-maintained whitelist always wins.
    matched, score = match_whitelist(title or filename, filename, cfg.get("whitelist", []))
    if matched:
        result.language = "zh"
        result.confidence = score
        result.source = "whitelist"
        result.need_audio = False
        result.matched = matched
        result.reasons = [f"命中白名单「{matched}」"]
        return result

    # 2) Filename tags such as (伴奏) / (BGM).
    tag = detect_instrumental_tag(
        title, filename, artist, keywords=cfg.get("instrumental_keywords", [])
    )
    if tag:
        result.language = "instrumental"
        result.confidence = 0.99
        result.source = "instrumental"
        result.need_audio = False
        result.matched = tag
        result.reasons = [f"文件名含纯音乐标记「{tag}」"]
        return result

    # 3) Whitelist fuzzy keywords (e.g. 军歌 / 祖国).
    fuzzy = match_keywords(f"{title} {filename}", cfg.get("fuzzy_keywords", []))
    if fuzzy:
        result.language = "zh"
        result.confidence = 0.93
        result.source = "whitelist"
        result.need_audio = False
        result.matched = fuzzy
        result.reasons = [f"命中中文关键词「{fuzzy}」"]
        return result

    text = f"{title} {artist}".strip()
    if not text:
        text = filename
    profile = scripts.profile(text)
    total = max(1, profile.letters)

    if profile.kana >= 1 and profile.hangul == 0:
        confidence = 0.94 if (profile.kana >= 2 or profile.han == 0) else 0.82
        result.language = "ja"
        result.confidence = confidence
        result.need_audio = False
        reasons.append(f"文件名含假名 {profile.kana} 个")
    elif profile.hangul >= 2 or (profile.hangul >= 1 and profile.hangul / total >= 0.3):
        result.language = "ko"
        result.confidence = 0.95
        result.need_audio = False
        reasons.append(f"文件名含谚文 {profile.hangul} 个")
    elif profile.han >= 1 and profile.kana == 0 and profile.hangul == 0:
        latin_part = profile.latin / total
        result.language = "zh"
        result.confidence = 0.80 if latin_part > 0.15 else 0.70
        result.need_audio = True
        reasons.append(f"文件名含汉字 {profile.han} 个，需听音确认")
    elif profile.cyrillic >= 1:
        result.language = "other"
        result.confidence = 0.85
        result.need_audio = False
        reasons.append("文件名含西里尔字母")
    elif profile.thai >= 1 or profile.arabic >= 1 or profile.hebrew >= 1 or profile.devanagari >= 1:
        result.language = "other"
        result.confidence = 0.85
        result.need_audio = False
        reasons.append("文件名含非中文/日韩文字")
    elif profile.greek >= 1 and profile.latin == 0:
        result.language = "other"
        result.confidence = 0.75
        result.need_audio = True
        reasons.append("文件名含希腊字母")
    elif profile.latin >= 1 and profile.han == 0 and profile.kana == 0 and profile.hangul == 0:
        hint, why = _latin_language_hint(text)
        if scripts.has_latin_diacritics(text) and not hint:
            result.language = "other"
            result.confidence = 0.62
            result.need_audio = True
            reasons.append("文件名含拉丁变音符号")
        elif hint:
            result.language = "other"
            result.confidence = 0.66
            result.need_audio = True
            reasons.append(why)
        else:
            result.language = "en"
            result.confidence = 0.58
            result.need_audio = True
            reasons.append("文件名仅为拉丁字母，暂判英语")
    else:
        result.language = "unknown"
        result.confidence = 0.2
        result.need_audio = True
        reasons.append("文件名特征不足")

    result.reasons = reasons
    if result.language == "unknown":
        result.reasons = [*reasons, "将交由音频分析"]
    else:
        result.reasons = [*reasons, f"预判：{display(result.language)}"]
    return result
