"""Small typed records shared by the store, services and API layer."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Track:
    id: str
    path: str
    folder: str
    filename: str
    ext: str
    size: int = 0
    mtime: float = 0.0
    title: str = ""
    artist: str = ""
    album: str = ""
    duration: float = 0.0
    bitrate: int = 0
    sample_rate: int = 0
    channels: int = 0
    has_cover: bool = False
    added_at: float = 0.0
    updated_at: float = 0.0
    missing: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Analysis:
    track_id: str
    language: str = "unknown"
    confidence: float = 0.0
    instrumental: bool = False
    score: float = 0.0
    source: str = "audio"          # name | audio | whitelist | manual
    reasons: list[str] = field(default_factory=list)
    windows: list[dict[str, Any]] = field(default_factory=list)
    engine: str = ""
    model: str = ""
    elapsed: float = 0.0
    signature: str = ""
    analyzed_at: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class NameResult:
    language: str = "unknown"
    confidence: float = 0.0
    source: str = "name"
    reasons: list[str] = field(default_factory=list)
    need_audio: bool = True
    matched: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
