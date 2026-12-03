"""SQLite persistence for the music library and analysis results."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import threading
import time
import unicodedata
from pathlib import Path
from typing import Any, Iterable

from .config import database_path
from .models import Analysis

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS tracks (
    id          TEXT PRIMARY KEY,
    path        TEXT NOT NULL UNIQUE,
    folder      TEXT NOT NULL,
    filename    TEXT NOT NULL,
    ext         TEXT NOT NULL,
    size        INTEGER DEFAULT 0,
    mtime       REAL DEFAULT 0,
    title       TEXT DEFAULT '',
    artist      TEXT DEFAULT '',
    album       TEXT DEFAULT '',
    duration    REAL DEFAULT 0,
    bitrate     INTEGER DEFAULT 0,
    sample_rate INTEGER DEFAULT 0,
    channels    INTEGER DEFAULT 0,
    has_cover   INTEGER DEFAULT 0,
    added_at    REAL DEFAULT 0,
    updated_at  REAL DEFAULT 0,
    missing     INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_tracks_folder ON tracks(folder);
CREATE INDEX IF NOT EXISTS idx_tracks_artist ON tracks(artist);
CREATE INDEX IF NOT EXISTS idx_tracks_missing ON tracks(missing);

CREATE TABLE IF NOT EXISTS analyses (
    track_id    TEXT PRIMARY KEY REFERENCES tracks(id) ON DELETE CASCADE,
    language    TEXT NOT NULL DEFAULT 'unknown',
    confidence  REAL NOT NULL DEFAULT 0,
    instrumental INTEGER NOT NULL DEFAULT 0,
    score       REAL NOT NULL DEFAULT 0,
    source      TEXT NOT NULL DEFAULT 'audio',
    reasons     TEXT NOT NULL DEFAULT '[]',
    windows     TEXT NOT NULL DEFAULT '[]',
    engine      TEXT DEFAULT '',
    model       TEXT DEFAULT '',
    elapsed     REAL DEFAULT 0,
    signature   TEXT DEFAULT '',
    analyzed_at REAL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_analyses_language ON analyses(language);

CREATE TABLE IF NOT EXISTS corrections (
    track_id  TEXT PRIMARY KEY REFERENCES tracks(id) ON DELETE CASCADE,
    language  TEXT NOT NULL,
    note      TEXT DEFAULT '',
    created_at REAL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS manual_library (
    id          TEXT PRIMARY KEY,
    artist      TEXT NOT NULL DEFAULT '',
    title       TEXT NOT NULL DEFAULT '',
    language    TEXT NOT NULL DEFAULT 'unknown',
    instrumental INTEGER NOT NULL DEFAULT 0,
    note        TEXT DEFAULT '',
    created_at  REAL DEFAULT 0,
    updated_at  REAL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_manual_artist ON manual_library(artist);
CREATE INDEX IF NOT EXISTS idx_manual_title ON manual_library(title);

CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""


def _match_text(value: str) -> str:
    text = unicodedata.normalize("NFKC", str(value or "")).casefold()
    text = re.sub(r"\s+", " ", text).strip()
    return text

# Effective values: a manual correction always wins over the model output.
_EFFECTIVE = """
    COALESCE(c.language, a.language) AS language,
    CASE WHEN c.language IS NOT NULL THEN 1.0 ELSE COALESCE(a.confidence, 0) END AS confidence,
    CASE WHEN c.language IS NOT NULL THEN (c.language = 'instrumental')
         ELSE COALESCE(a.instrumental, 0) END AS instrumental,
    COALESCE(a.score, 0) AS score,
    CASE WHEN c.language IS NOT NULL THEN 'manual' ELSE COALESCE(a.source, '') END AS source,
    a.analyzed_at, a.reasons, a.windows, a.engine, a.model, a.elapsed,
    a.track_id AS analyzed_id, c.note AS correction_note, c.language AS corrected_language
"""

_SORTS = {
    "recent": "t.added_at DESC, t.path ASC",
    "added": "t.added_at DESC",
    "title": "t.title COLLATE NOCASE ASC, t.artist COLLATE NOCASE ASC",
    "artist": "t.artist COLLATE NOCASE ASC, t.title COLLATE NOCASE ASC",
    "duration": "t.duration DESC",
    "confidence": "confidence DESC, t.added_at DESC",
    "confidence_asc": "confidence ASC, t.added_at DESC",
    "language": "language ASC, confidence DESC",
    "analyzed": "COALESCE(a.analyzed_at, 0) DESC",
    "path": "t.path COLLATE NOCASE ASC",
}

_LANGUAGE_FILTERS = {
    "unanalyzed": "a.track_id IS NULL",
    "instrumental": "COALESCE(c.language, a.language) = 'instrumental'",
    "unknown": "COALESCE(c.language, a.language) = 'unknown'",
    "lowconf": "a.track_id IS NOT NULL AND COALESCE(a.confidence, 0) < 0.75 "
               "AND c.language IS NULL",
    "corrected": "c.track_id IS NOT NULL",
}


def _now() -> float:
    return time.time()


class Store:
    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path else database_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        self._write_lock = threading.RLock()
        self._init_schema()

    # ------------------------------------------------------------------ core
    def _conn(self) -> sqlite3.Connection:
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(str(self.path), timeout=30, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("PRAGMA busy_timeout=30000")
            self._local.conn = conn
        return conn

    def _init_schema(self) -> None:
        with self._write_lock:
            conn = self._conn()
            conn.executescript(SCHEMA)
            conn.commit()

    def close(self) -> None:
        conn = getattr(self._local, "conn", None)
        if conn is not None:
            conn.close()
            self._local.conn = None

    # --------------------------------------------------------------- tracks
    def upsert_tracks(self, tracks: Iterable[dict[str, Any]]) -> int:
        rows = list(tracks)
        if not rows:
            return 0
        cols = (
            "id", "path", "folder", "filename", "ext", "size", "mtime", "title",
            "artist", "album", "duration", "bitrate", "sample_rate", "channels",
            "has_cover", "added_at", "updated_at", "missing",
        )
        now = _now()
        payload = []
        for track in rows:
            item = []
            for col in cols:
                if col == "has_cover":
                    value: Any = 1 if track.get("has_cover") else 0
                elif col == "added_at":
                    value = track.get("added_at") or now
                elif col == "updated_at":
                    value = track.get("updated_at") or now
                elif col == "missing":
                    value = 1 if track.get("missing") else 0
                else:
                    value = track.get(col, "")
                item.append(value)
            payload.append(tuple(item))
        placeholders = ",".join("?" for _ in cols)
        updates = ",".join(f"{col}=excluded.{col}" for col in cols if col not in ("id", "path", "added_at"))
        sql = (
            f"INSERT INTO tracks ({','.join(cols)}) VALUES ({placeholders}) "
            f"ON CONFLICT(path) DO UPDATE SET {updates}"
        )
        with self._write_lock:
            conn = self._conn()
            conn.executemany(sql, payload)
            conn.commit()
        return len(payload)

    def mark_scope_missing(self, roots: Iterable[str]) -> None:
        roots = [str(Path(r)) for r in roots if r]
        if not roots:
            return
        clauses = " OR ".join("(t.folder = ? OR t.folder LIKE ?)" for _ in roots)
        args: list[Any] = []
        for root in roots:
            args.extend([root, root.rstrip("\\/") + "%"])
        with self._write_lock:
            conn = self._conn()
            conn.execute(f"UPDATE tracks t SET missing = 1 WHERE {clauses}", args)
            conn.commit()

    def clear_missing(self) -> None:
        with self._write_lock:
            conn = self._conn()
            conn.execute("UPDATE tracks SET missing = 0")
            conn.commit()

    def finalize_scan(self, roots: Iterable[str], seen_paths: Iterable[str]) -> None:
        """Mark tracks under ``roots`` that were not seen in this scan as missing."""
        roots = [str(Path(r)) for r in roots if r]
        seen = list(seen_paths)
        with self._write_lock:
            conn = self._conn()
            conn.execute("CREATE TEMP TABLE IF NOT EXISTS _seen (path TEXT PRIMARY KEY)")
            conn.execute("DELETE FROM _seen")
            conn.executemany("INSERT OR IGNORE INTO _seen(path) VALUES(?)", [(p,) for p in seen])
            if roots:
                clauses = " OR ".join("(folder = ? OR folder LIKE ?)" for _ in roots)
                args: list[Any] = []
                for root in roots:
                    args.extend([root, root.rstrip("\\/") + "%"])
                conn.execute(f"UPDATE tracks SET missing = 1 WHERE {clauses}", args)
                conn.execute(
                    "UPDATE tracks SET missing = 0 WHERE path IN (SELECT path FROM _seen)"
                )
            conn.commit()

    def get_track(self, track_id: str) -> dict[str, Any] | None:
        row = self._conn().execute(
            f"""SELECT t.*, {_EFFECTIVE}
                FROM tracks t
                LEFT JOIN analyses a ON a.track_id = t.id
                LEFT JOIN corrections c ON c.track_id = t.id
                WHERE t.id = ?""",
            (track_id,),
        ).fetchone()
        return self._row_to_track(row, with_analysis=True) if row else None

    def get_track_by_path(self, path: str) -> dict[str, Any] | None:
        row = self._conn().execute("SELECT id FROM tracks WHERE path = ?", (path,)).fetchone()
        return self.get_track(row["id"]) if row else None

    def existing_map(self) -> dict[str, dict[str, Any]]:
        rows = self._conn().execute("SELECT path, size, mtime FROM tracks").fetchall()
        return {row["path"]: {"size": row["size"], "mtime": row["mtime"]} for row in rows}

    def get_tracks_by_ids(self, ids: Iterable[str]) -> list[dict[str, Any]]:
        ids = list(ids)
        if not ids:
            return []
        chunks = [ids[i:i + 400] for i in range(0, len(ids), 400)]
        out: list[dict[str, Any]] = []
        for chunk in chunks:
            marks = ",".join("?" for _ in chunk)
            rows = self._conn().execute(
                f"SELECT * FROM tracks WHERE id IN ({marks})", chunk
            ).fetchall()
            out.extend(dict(row) for row in rows)
        return out

    def list_tracks(
        self,
        query: str = "",
        language: str = "",
        sort: str = "recent",
        offset: int = 0,
        limit: int = 100,
        folder: str = "",
        include_missing: bool = False,
    ) -> tuple[list[dict[str, Any]], int]:
        where: list[str] = []
        args: list[Any] = []
        if not include_missing:
            where.append("t.missing = 0")
        if query:
            where.append(
                "(t.title LIKE ? OR t.artist LIKE ? OR t.album LIKE ? OR t.filename LIKE ? OR t.path LIKE ?)"
            )
            like = f"%{query}%"
            args.extend([like] * 5)
        if folder:
            where.append("(t.folder = ? OR t.folder LIKE ?)")
            args.extend([folder, folder.rstrip("\\/") + "%"])
        if language:
            condition = _LANGUAGE_FILTERS.get(language)
            if condition:
                where.append(condition)
            else:
                where.append("COALESCE(c.language, a.language) = ?")
                args.append(language)
        clause = f"WHERE {' AND '.join(where)}" if where else ""
        order = _SORTS.get(sort, _SORTS["recent"])
        conn = self._conn()
        total = conn.execute(
            f"""SELECT COUNT(*) FROM tracks t
                LEFT JOIN analyses a ON a.track_id = t.id
                LEFT JOIN corrections c ON c.track_id = t.id
                {clause}""",
            args,
        ).fetchone()[0]
        rows = conn.execute(
            f"""SELECT t.*, {_EFFECTIVE}
                FROM tracks t
                LEFT JOIN analyses a ON a.track_id = t.id
                LEFT JOIN corrections c ON c.track_id = t.id
                {clause}
                ORDER BY {order}
                LIMIT ? OFFSET ?""",
            [*args, max(1, int(limit)), max(0, int(offset))],
        ).fetchall()
        return [self._row_to_track(row) for row in rows], int(total)

    @staticmethod
    def _row_to_track(row: sqlite3.Row, with_analysis: bool = True) -> dict[str, Any]:
        data = dict(row)
        track = {
            key: data.get(key)
            for key in (
                "id", "path", "folder", "filename", "ext", "size", "mtime", "title",
                "artist", "album", "duration", "bitrate", "sample_rate", "channels",
                "has_cover", "added_at", "updated_at", "missing",
            )
        }
        track["has_cover"] = bool(track.get("has_cover"))
        track["missing"] = bool(track.get("missing"))
        if with_analysis:
            if data.get("analyzed_id"):
                reasons: list[str] = []
                windows: list[dict[str, Any]] = []
                try:
                    reasons = json.loads(data.get("reasons") or "[]")
                except Exception:
                    pass
                try:
                    windows = json.loads(data.get("windows") or "[]")
                except Exception:
                    pass
                track["analysis"] = {
                    "language": data.get("language") or "unknown",
                    "confidence": float(data.get("confidence") or 0),
                    "instrumental": bool(data.get("instrumental")),
                    "score": float(data.get("score") or 0),
                    "source": data.get("source") or "",
                    "analyzed_at": data.get("analyzed_at") or 0,
                    "reasons": reasons,
                    "windows": windows,
                    "engine": data.get("engine") or "",
                    "model": data.get("model") or "",
                    "elapsed": data.get("elapsed") or 0,
                }
            else:
                track["analysis"] = None
            track["language"] = data.get("language") or "unknown"
            track["confidence"] = float(data.get("confidence") or 0)
            track["source"] = data.get("source") or ""
            track["corrected"] = bool(data.get("corrected_language"))
            track["correction_note"] = data.get("correction_note") or ""
        return track

    # ------------------------------------------------------------- analyses
    def save_analysis(self, analysis: Analysis | dict[str, Any]) -> None:
        data = analysis.to_dict() if isinstance(analysis, Analysis) else dict(analysis)
        with self._write_lock:
            conn = self._conn()
            conn.execute(
                """INSERT INTO analyses
                   (track_id, language, confidence, instrumental, score, source,
                    reasons, windows, engine, model, elapsed, signature, analyzed_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(track_id) DO UPDATE SET
                     language=excluded.language, confidence=excluded.confidence,
                     instrumental=excluded.instrumental, score=excluded.score,
                     source=excluded.source, reasons=excluded.reasons,
                     windows=excluded.windows, engine=excluded.engine,
                     model=excluded.model, elapsed=excluded.elapsed,
                     signature=excluded.signature, analyzed_at=excluded.analyzed_at""",
                (
                    data["track_id"], data.get("language", "unknown"),
                    float(data.get("confidence") or 0),
                    1 if data.get("instrumental") else 0,
                    float(data.get("score") or 0),
                    data.get("source", "audio"),
                    json.dumps(data.get("reasons") or [], ensure_ascii=False),
                    json.dumps(data.get("windows") or [], ensure_ascii=False),
                    data.get("engine", ""), data.get("model", ""),
                    float(data.get("elapsed") or 0), data.get("signature", ""),
                    float(data.get("analyzed_at") or _now()),
                ),
            )
            conn.commit()

    def get_analysis(self, track_id: str) -> dict[str, Any] | None:
        row = self._conn().execute("SELECT * FROM analyses WHERE track_id = ?", (track_id,)).fetchone()
        return dict(row) if row else None

    def delete_analyses(self, track_ids: Iterable[str]) -> None:
        ids = list(track_ids)
        if not ids:
            return
        with self._write_lock:
            conn = self._conn()
            conn.executemany("DELETE FROM analyses WHERE track_id = ?", [(i,) for i in ids])
            conn.commit()

    # ---------------------------------------------------------- corrections
    def save_correction(self, track_id: str, language: str, note: str = "") -> None:
        with self._write_lock:
            conn = self._conn()
            conn.execute(
                """INSERT INTO corrections (track_id, language, note, created_at)
                   VALUES (?,?,?,?)
                   ON CONFLICT(track_id) DO UPDATE SET
                     language=excluded.language, note=excluded.note,
                     created_at=excluded.created_at""",
                (track_id, language, note, _now()),
            )
            conn.commit()

    def clear_correction(self, track_id: str) -> None:
        with self._write_lock:
            conn = self._conn()
            conn.execute("DELETE FROM corrections WHERE track_id = ?", (track_id,))
            conn.commit()

    # --------------------------------------------------- manual library
    @staticmethod
    def manual_key(artist: str, title: str) -> str:
        raw = f"{_match_text(artist)}\x00{_match_text(title)}"
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:20]

    def manual_rules(self, query: str = "", offset: int = 0, limit: int = 500) -> tuple[list[dict[str, Any]], int]:
        conn = self._conn()
        where = ""
        params: list[Any] = []
        if query.strip():
            like = f"%{query.strip()}%"
            where = "WHERE artist LIKE ? OR title LIKE ? OR note LIKE ?"
            params = [like, like, like]
        total = conn.execute(f"SELECT COUNT(*) FROM manual_library {where}", params).fetchone()[0]
        rows = conn.execute(
            f"""SELECT * FROM manual_library {where}
                ORDER BY updated_at DESC, artist COLLATE NOCASE LIMIT ? OFFSET ?""",
            [*params, max(1, int(limit)), max(0, int(offset))],
        ).fetchall()
        return [dict(row) for row in rows], int(total)

    def all_manual_rules(self) -> list[dict[str, Any]]:
        rows = self._conn().execute("SELECT * FROM manual_library ORDER BY artist COLLATE NOCASE").fetchall()
        return [dict(row) for row in rows]

    def find_manual_rule(self, artist: str, title: str) -> dict[str, Any] | None:
        row = self._conn().execute(
            "SELECT * FROM manual_library WHERE id = ?", (self.manual_key(artist, title),)
        ).fetchone()
        return dict(row) if row else None

    def save_manual_rule(self, artist: str, title: str, language: str,
                         instrumental: bool = False, note: str = "",
                         rule_id: str | None = None) -> dict[str, Any]:
        artist = str(artist or "").strip()
        title = str(title or "").strip()
        if not title:
            raise ValueError("歌名不能为空")
        new_id = self.manual_key(artist, title)
        now = _now()
        with self._write_lock:
            conn = self._conn()
            if rule_id and rule_id != new_id:
                conn.execute("DELETE FROM manual_library WHERE id = ?", (rule_id,))
            conn.execute(
                """INSERT INTO manual_library
                   (id, artist, title, language, instrumental, note, created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET
                     artist=excluded.artist, title=excluded.title,
                     language=excluded.language, instrumental=excluded.instrumental,
                     note=excluded.note, updated_at=excluded.updated_at""",
                (new_id, artist, title, language, 1 if instrumental else 0, note, now, now),
            )
            conn.commit()
        return {"id": new_id, "artist": artist, "title": title, "language": language,
                "instrumental": bool(instrumental), "note": note, "updated_at": now}

    def delete_manual_rule(self, rule_id: str) -> None:
        with self._write_lock:
            conn = self._conn()
            conn.execute("DELETE FROM manual_library WHERE id = ?", (rule_id,))
            conn.commit()

    def clear_manual_library(self) -> dict[str, int]:
        with self._write_lock:
            conn = self._conn()
            count = conn.execute("SELECT COUNT(*) FROM manual_library").fetchone()[0]
            conn.execute("DELETE FROM manual_library")
            conn.commit()
        return {"deleted": int(count)}

    def manual_count(self) -> int:
        return int(self._conn().execute("SELECT COUNT(*) FROM manual_library").fetchone()[0])

    # ----------------------------------------------------------------- stats
    def clear_library(self) -> dict[str, int]:
        """Remove the index only; audio files on disk are never touched."""
        with self._write_lock:
            conn = self._conn()
            tracks = conn.execute("SELECT COUNT(*) FROM tracks").fetchone()[0]
            conn.execute("DELETE FROM analyses")
            conn.execute("DELETE FROM corrections")
            conn.execute("DELETE FROM tracks")
            conn.commit()
        return {"tracks": int(tracks)}

    def list_track_ids(self, query: str = "", language: str = "", folder: str = "",
                       include_missing: bool = False) -> list[str]:
        rows, _ = self.list_tracks(query=query, language=language, sort="recent",
                                   offset=0, limit=200000, folder=folder,
                                   include_missing=include_missing)
        return [row["id"] for row in rows]

    def stats(self) -> dict[str, Any]:
        conn = self._conn()
        total = conn.execute("SELECT COUNT(*) FROM tracks WHERE missing = 0").fetchone()[0]
        duration = conn.execute("SELECT COALESCE(SUM(duration),0) FROM tracks WHERE missing = 0").fetchone()[0]
        analyzed = conn.execute(
            "SELECT COUNT(*) FROM tracks t JOIN analyses a ON a.track_id=t.id WHERE t.missing=0"
        ).fetchone()[0]
        manual = conn.execute(
            "SELECT COUNT(*) FROM tracks t JOIN corrections c ON c.track_id=t.id WHERE t.missing=0"
        ).fetchone()[0]
        instrumental = conn.execute(
            """SELECT COUNT(*) FROM tracks t
               LEFT JOIN analyses a ON a.track_id=t.id
               LEFT JOIN corrections c ON c.track_id=t.id
               WHERE t.missing=0 AND COALESCE(c.language, a.language)='instrumental'"""
        ).fetchone()[0]
        avg_conf = conn.execute(
            """SELECT COALESCE(AVG(CASE WHEN c.language IS NOT NULL THEN 1.0 ELSE a.confidence END),0)
               FROM tracks t JOIN analyses a ON a.track_id=t.id
               LEFT JOIN corrections c ON c.track_id=t.id WHERE t.missing=0"""
        ).fetchone()[0]
        rows = conn.execute(
            """SELECT COALESCE(c.language, a.language) AS language, COUNT(*) AS count,
                      COALESCE(AVG(a.confidence),0) AS avg_confidence
               FROM tracks t JOIN analyses a ON a.track_id=t.id
               LEFT JOIN corrections c ON c.track_id=t.id
               WHERE t.missing=0
               GROUP BY 1 ORDER BY count DESC"""
        ).fetchall()
        sources = conn.execute(
            """SELECT COALESCE(a.source,'') AS source, COUNT(*) AS count
               FROM tracks t JOIN analyses a ON a.track_id=t.id
               WHERE t.missing=0 GROUP BY source ORDER BY count DESC"""
        ).fetchall()
        buckets = {"0-0.5": 0, "0.5-0.7": 0, "0.7-0.85": 0, "0.85-1.0": 0}
        for row in conn.execute(
            """SELECT a.confidence AS confidence FROM tracks t
               JOIN analyses a ON a.track_id=t.id WHERE t.missing=0"""
        ):
            value = float(row["confidence"] or 0)
            if value < 0.5:
                buckets["0-0.5"] += 1
            elif value < 0.7:
                buckets["0.5-0.7"] += 1
            elif value < 0.85:
                buckets["0.7-0.85"] += 1
            else:
                buckets["0.85-1.0"] += 1
        lowconf = conn.execute(
            """SELECT COUNT(*) FROM tracks t JOIN analyses a ON a.track_id=t.id
               WHERE t.missing=0 AND COALESCE(a.confidence,0) < 0.75"""
        ).fetchone()[0]
        return {
            "total": total,
            "analyzed": analyzed,
            "manual": manual,
            "instrumental": instrumental,
            "lowconf": lowconf,
            "duration": float(duration or 0),
            "avg_confidence": float(avg_conf or 0),
            "by_language": {row["language"]: int(row["count"]) for row in rows},
            "by_source": [dict(row) for row in sources],
            "confidence_buckets": buckets,
            "manual_entries": self.manual_count(),
        }

    def report_rows(self) -> list[dict[str, Any]]:
        rows = self._conn().execute(
            f"""SELECT t.*, {_EFFECTIVE}
                FROM tracks t
                LEFT JOIN analyses a ON a.track_id=t.id
                LEFT JOIN corrections c ON c.track_id=t.id
                ORDER BY t.path COLLATE NOCASE"""
        ).fetchall()
        return [self._row_to_track(row) for row in rows]

    def corrections(self) -> list[dict[str, Any]]:
        rows = self._conn().execute(
            """SELECT c.*, t.title, t.artist, t.path, a.language AS predicted
               FROM corrections c
               JOIN tracks t ON t.id = c.track_id
               LEFT JOIN analyses a ON a.track_id = c.track_id
               ORDER BY c.created_at DESC"""
        ).fetchall()
        return [dict(row) for row in rows]

    def tracks_for_scope(
        self,
        scope: str = "unanalyzed",
        ids: Iterable[str] | None = None,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        where: list[str] = ["t.missing = 0"]
        args: list[Any] = []
        if scope == "selected" and ids:
            id_list = list(ids)
            marks = ",".join("?" for _ in id_list)
            where.append(f"t.id IN ({marks})")
            args.extend(id_list)
        elif scope == "unanalyzed":
            where.append("a.track_id IS NULL")
        elif scope == "instrumental":
            where.append("COALESCE(c.language, a.language) = 'instrumental'")
        elif scope == "lowconf":
            where.append(
                "a.track_id IS NOT NULL AND COALESCE(a.confidence,0) < 0.75 AND c.track_id IS NULL"
            )
        sql = f"""SELECT t.* FROM tracks t
                  LEFT JOIN analyses a ON a.track_id=t.id
                  LEFT JOIN corrections c ON c.track_id=t.id
                  WHERE {' AND '.join(where)}
                  ORDER BY t.path COLLATE NOCASE"""
        if limit:
            sql += f" LIMIT {int(limit)}"
        rows = self._conn().execute(sql, args).fetchall()
        return [dict(row) for row in rows]

    def all_paths(self) -> set[str]:
        return {row[0] for row in self._conn().execute("SELECT path FROM tracks")}

    def set_meta(self, key: str, value: str) -> None:
        with self._write_lock:
            conn = self._conn()
            conn.execute(
                "INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value),
            )
            conn.commit()

    def get_meta(self, key: str) -> str | None:
        row = self._conn().execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row[0] if row else None
