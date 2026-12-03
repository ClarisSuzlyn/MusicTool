"""Unicode script statistics used by the filename-based classifier."""
from __future__ import annotations

import unicodedata
from dataclasses import asdict, dataclass


@dataclass
class ScriptProfile:
    han: int = 0
    kana: int = 0
    hangul: int = 0
    latin: int = 0
    cyrillic: int = 0
    thai: int = 0
    arabic: int = 0
    hebrew: int = 0
    devanagari: int = 0
    greek: int = 0
    other: int = 0
    letters: int = 0

    def to_dict(self) -> dict[str, int]:
        return asdict(self)


def _bucket(ch: str) -> str:
    code = ord(ch)
    if (
        0x4E00 <= code <= 0x9FFF
        or 0x3400 <= code <= 0x4DBF
        or 0xF900 <= code <= 0xFAFF
        or 0x20000 <= code <= 0x2FA1F
    ):
        return "han"
    if 0x3040 <= code <= 0x30FF or code == 0x30FC or 0xFF66 <= code <= 0xFF9F:
        return "kana"
    if 0xAC00 <= code <= 0xD7AF or 0x1100 <= code <= 0x11FF or 0x3130 <= code <= 0x318F:
        return "hangul"
    if (
        0x0041 <= code <= 0x005A
        or 0x0061 <= code <= 0x007A
        or 0x00C0 <= code <= 0x024F
        or 0x1E00 <= code <= 0x1EFF
    ):
        return "latin"
    if 0x0400 <= code <= 0x04FF or 0x0500 <= code <= 0x052F:
        return "cyrillic"
    if 0x0E00 <= code <= 0x0E7F:
        return "thai"
    if 0x0600 <= code <= 0x06FF or 0x0750 <= code <= 0x077F or 0xFB50 <= code <= 0xFEFF:
        return "arabic"
    if 0x0590 <= code <= 0x05FF:
        return "hebrew"
    if 0x0900 <= code <= 0x097F:
        return "devanagari"
    if 0x0370 <= code <= 0x03FF:
        return "greek"
    return "other"


def profile(text: str) -> ScriptProfile:
    result = ScriptProfile()
    normalized = unicodedata.normalize("NFKC", text or "")
    for ch in normalized:
        if ch.isspace() or ch.isdigit():
            continue
        category = unicodedata.category(ch)
        if not (category.startswith("L") or category.startswith("M")):
            continue
        bucket = _bucket(ch)
        setattr(result, bucket, getattr(result, bucket) + 1)
        result.letters += 1
    return result


def has_latin_diacritics(text: str) -> bool:
    normalized = unicodedata.normalize("NFC", text or "")
    return any(
        0x00C0 <= ord(ch) <= 0x024F or 0x1E00 <= ord(ch) <= 0x1EFF
        for ch in normalized
    )


def summarize(text: str) -> dict:
    p = profile(text)
    data = p.to_dict()
    letters = max(1, p.letters)
    data["ratios"] = {key: round(value / letters, 3) for key, value in p.to_dict().items() if key != "letters"}
    return data
