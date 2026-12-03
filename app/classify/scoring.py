"""Aggregation of per-window Whisper results into one explainable decision."""
from __future__ import annotations

from typing import Any

from .langs import display, normalize

VOICE_THRESHOLD_DEFAULT = 0.6


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def _max_energy(windows: list[dict[str, Any]]) -> float:
    return max([float(w.get("energy") or 0) for w in windows] or [0.0]) or 1.0


def aggregate(windows: list[dict[str, Any]], settings: dict[str, Any]) -> dict[str, Any]:
    cfg = settings.get("classify", {})
    thresholds = cfg.get("thresholds", {})
    blacklist = set(cfg.get("blacklist", []))
    blacklist_trust = float(thresholds.get("blacklist_trust", 0.8))
    vocal_no_speech = float(thresholds.get("vocal_no_speech", VOICE_THRESHOLD_DEFAULT))
    min_chars = int(thresholds.get("min_vocal_chars", 2))

    max_energy = _max_energy(windows)
    votes: dict[str, float] = {}
    weights: list[tuple[dict[str, Any], float]] = []
    skipped_blacklist = 0
    valid_count = 0

    for window in windows:
        language = (window.get("language") or "unknown").lower()
        confidence = _clamp(float(window.get("confidence") or 0))
        energy = float(window.get("energy") or 0)
        weight = (0.25 + 0.75 * confidence) * (0.30 + 0.70 * _clamp(energy / max_energy))
        if language in ("unknown", ""):
            weights.append((window, weight))
            continue
        if language in blacklist and confidence < blacklist_trust:
            skipped_blacklist += 1
            weights.append((window, weight))
            continue
        votes[language] = votes.get(language, 0.0) + weight
        weights.append((window, weight))
        valid_count += 1

    total_vote = sum(votes.values())
    top_language = max(votes, key=votes.get) if votes else ""
    top_share = votes.get(top_language, 0.0) / total_vote if total_vote else 0.0
    second_share = 0.0
    if len(votes) > 1:
        ordered = sorted(votes.values(), reverse=True)
        second_share = ordered[1] / total_vote
    margin = top_share - second_share

    top_indices = [
        i for i, w in enumerate(windows)
        if (w.get("language") or "").lower() == top_language and w.get("language")
    ]
    if top_indices:
        total_w = sum(weights[i][1] for i in top_indices)
        mean_conf = (
            sum(float(windows[i].get("confidence") or 0) * weights[i][1] for i in top_indices)
            / total_w
            if total_w else 0.0
        )
    else:
        mean_conf = 0.0

    if valid_count:
        agreeing = sum(
            1 for window in windows
            if (window.get("language") or "").lower() == top_language
            and not (
                top_language in blacklist
                and float(window.get("confidence") or 0) < blacklist_trust
            )
        )
        agreement = min(1.0, agreeing / valid_count)
    else:
        agreement = 0.0

    transcribed = [w for w in windows if w.get("no_speech") is not None]
    if transcribed:
        vocal_weight = 0.0
        total_transcribed_weight = 0.0
        for window, weight in weights:
            if window.get("no_speech") is None:
                continue
            total_transcribed_weight += weight
            text = (window.get("text") or "").strip()
            if float(window.get("no_speech") or 1) < vocal_no_speech and len(text) >= min_chars:
                vocal_weight += weight
        voice_ratio = vocal_weight / total_transcribed_weight if total_transcribed_weight else 0.0
        voice_measured = True
    else:
        voice_ratio = _clamp(mean_conf / 0.75)
        voice_measured = False

    conf_term = 1.0 - _clamp(mean_conf / 0.85)
    agree_term = 1.0 - _clamp(agreement)
    voice_term = 1.0 - _clamp(voice_ratio)
    no_vote_term = 1.0 if total_vote <= 0.001 else 0.0
    score = (
        0.35 * conf_term
        + 0.20 * agree_term
        + 0.30 * voice_term
        + 0.15 * no_vote_term
    )
    # Transcription is the strongest evidence available: no speech at all
    # strongly suggests an instrumental, clear speech strongly suggests vocals.
    if voice_measured:
        if voice_ratio <= 0.15:
            score = max(score, 0.68)
        elif voice_ratio >= 0.60:
            score = min(score, 0.40)
    elif total_vote <= 0.001:
        # No language votes and no transcription evidence: we know nothing.
        # Do not turn missing evidence into a confident "instrumental".
        score = min(score, 0.45)
    score = round(_clamp(score), 4)

    return {
        "top_language": top_language,
        "top_share": round(top_share, 4),
        "second_share": round(second_share, 4),
        "margin": round(margin, 4),
        "agreement": round(agreement, 4),
        "mean_confidence": round(mean_conf, 4),
        "voice_ratio": round(voice_ratio, 4),
        "voice_measured": voice_measured,
        "instrumental_score": score,
        "skipped_blacklist": skipped_blacklist,
        "valid_windows": valid_count,
        "window_count": len(windows),
        "votes": {key: round(value, 4) for key, value in votes.items()},
    }


def decide(
    windows: list[dict[str, Any]],
    duration: float,
    settings: dict[str, Any],
    mode: str = "standard",
) -> dict[str, Any]:
    cfg = settings.get("classify", {})
    thresholds = cfg.get("thresholds", {})
    instrumental_threshold = float(thresholds.get("instrumental", 0.55))
    language_min = float(thresholds.get("language_confidence", 0.5))
    agreement_min = float(thresholds.get("agreement", 0.5))
    other_min = float(thresholds.get("other_min_confidence", 0.6))
    short_seconds = float(thresholds.get("short_track_seconds", 20))

    metrics = aggregate(windows, settings)
    score = float(metrics["instrumental_score"])
    top = metrics["top_language"]
    mean_conf = float(metrics["mean_confidence"])
    agreement = float(metrics["agreement"])
    reasons: list[str] = []

    if not windows:
        reasons.append("没有可用的音频窗口")
    reasons.append(
        f"采样 {metrics['window_count']} 个窗口，有效语种窗口 {metrics['valid_windows']} 个"
    )
    if top:
        reasons.append(
            f"主语种 {display(normalize(top))}：平均置信度 {mean_conf:.0%}，窗口一致度 {agreement:.0%}，领先 {metrics['margin']:.0%}"
        )
    if metrics["voice_measured"]:
        reasons.append(f"人声窗口占比 {metrics['voice_ratio']:.0%}")
    else:
        reasons.append(f"未做人声校验，按置信度估算人声比例 {metrics['voice_ratio']:.0%}")
    if metrics["skipped_blacklist"]:
        reasons.append(f"忽略 {metrics['skipped_blacklist']} 个黑名单低置信窗口")
    reasons.append(f"纯音乐评分 {score:.2f}（阈值 {instrumental_threshold:.2f}）")

    instrumental = score >= instrumental_threshold
    language = "unknown"
    confidence = 0.0

    if instrumental:
        language = "instrumental"
        confidence = score
        reasons.append("判定为纯音乐")
    else:
        if top and mean_conf >= 0.30:
            language = normalize(top)
            confidence = mean_conf * (0.55 + 0.45 * _clamp(agreement))
            if language == "other" and mean_conf < other_min:
                language = "unknown"
                confidence = min(confidence, 0.5)
                reasons.append(f"非主体语种置信度不足 {other_min:.0%}，标记为未识别")
            if mean_conf < language_min:
                reasons.append(f"语言置信度低于阈值 {language_min:.0%}，建议人工复核")
            if agreement < agreement_min:
                reasons.append(f"窗口一致度低于阈值 {agreement_min:.0%}，建议人工复核")
        else:
            language = "unknown"
            confidence = min(0.45, score + 0.1)
            reasons.append("有效语种证据不足，标记为未识别")

    if duration and duration < short_seconds:
        confidence = min(confidence, 0.60)
        reasons.append(f"歌曲仅 {duration:.0f} 秒，结果置信度已封顶")

    if mode in ("strict", "deep"):
        reasons.append("严格/深度模式：所有窗口均参与判定")

    return {
        "language": language,
        "confidence": round(_clamp(confidence), 4),
        "instrumental": language == "instrumental",
        "score": score,
        "reasons": reasons,
        "metrics": metrics,
    }
