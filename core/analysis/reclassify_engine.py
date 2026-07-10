"""
策略测试引擎 - 基于已有窗口数据重新判定
不调用 Whisper，复用 AudioClassifier 的判定逻辑
"""
from typing import List, Dict, Tuple
from core.utils.logger_config import get_logger
from core.classify.audio_classifier import AudioClassifier

logger = get_logger(__name__)


def _map_to_standard_lang(lang: str) -> str:
    """将语种代码映射为标准分类语种名称"""
    if not lang:
        return "unknown"
    mapping = {
        "zh": "chinese",
        "ja": "japanese",
        "ko": "korean",
        "en": "english",
        "vi": "other",
        "fr": "other",
        "la": "other",
        "es": "other",
        "ru": "other",
        "instrumental": "instrumental",
        "other": "other",
        "unknown": "unknown",
    }
    # 如果 lang 已经是标准名称（如 chinese），直接返回
    if lang in mapping.values():
        return lang
    return mapping.get(lang, lang)


def reclassify_from_data(
    songs: List[Dict],
    mode: str,  # "mode3" 或 "mode4"
    params: Dict = None
) -> List[Dict]:
    """
    基于已有的窗口数据重新判定（不调用Whisper）
    mode: "mode3" 或 "mode4"
    params: 参数覆盖，如 {"high_conf_ratio_threshold": 0.25, "enhanced_max_windows": 8}
    """
    if params is None:
        params = {}

    # 创建 AudioClassifier 实例
    classifier = AudioClassifier(enable_transcribe=True, model_name="small", device="auto")

    # 应用参数覆盖
    if "high_conf_ratio_threshold" in params:
        classifier.high_conf_ratio_threshold = params["high_conf_ratio_threshold"]
    if "high_conf_ratio_exemption" in params:
        classifier.high_conf_ratio_exemption = params["high_conf_ratio_exemption"]
    if "enhanced_max_windows" in params and mode == "mode4":
        classifier.max_windows = params["enhanced_max_windows"]
    if "enhanced_instrumental_threshold" in params and mode == "mode4":
        classifier.instrumental_threshold = params["enhanced_instrumental_threshold"]
    if "best_conf_exemption" in params:
        classifier.best_conf_exemption = params["best_conf_exemption"]

    # 模式4特殊配置
    orig_max_windows = classifier.max_windows
    orig_instrumental_threshold = classifier.instrumental_threshold
    orig_enable_transcribe = classifier.enable_transcribe

    if mode == "mode4":
        classifier.max_windows = params.get("enhanced_max_windows", 8)
        classifier.instrumental_threshold = params.get("enhanced_instrumental_threshold", 0.55)
        classifier.enable_transcribe = False
    else:
        # 模式3使用原有参数
        classifier.max_windows = params.get("max_windows", 5)
        classifier.enable_transcribe = True

    results = []
    for song in songs:
        # 检查是否有窗口数据
        window_data = song.get("window_data", [])
        if not window_data:
            # 白名单歌曲，没有窗口数据，直接保留原判定
            song_copy = song.copy()
            final_lang = song.get("classify_lang", "unknown")
            song_copy["reclassify_lang"] = _map_to_standard_lang(final_lang)
            song_copy["reclassify_trigger_step"] = "白名单（无窗口数据）"
            song_copy["reclassify_is_instrumental"] = (final_lang == "instrumental")
            results.append(song_copy)
            continue

        # 提取统计信息
        best_lang = max([(lang, conf) for lang, conf, _, _ in window_data], key=lambda x: x[1])[0] if window_data else "unknown"
        best_conf = max([conf for _, conf, _, _ in window_data]) if window_data else 0.0
        lang_dist = {}
        for lang, _, _, _ in window_data:
            if lang != "unknown":
                lang_dist[lang] = lang_dist.get(lang, 0) + 1
        lang_diversity = len(lang_dist)
        high_conf_ratio = sum(1 for _, conf, _, _ in window_data if conf >= classifier.instrumental_threshold) / len(window_data) if window_data else 0.0
        main_count = sum(1 for lang, _, _, _ in window_data if lang == best_lang)
        main_lang_ratio = main_count / len(window_data) if window_data else 0.0
        active_ratio = song.get("active_ratio", 0.0)
        active_window_ratio = song.get("active_window_ratio", 0.0)
        total_duration = song.get("duration", 0.0)

        # 应用判定规则（复用 AudioClassifier 中的逻辑）
        # 这里直接调用 AudioClassifier 的判定部分（需要提取为独立方法）
        # 由于 AudioClassifier 尚未提供独立的判定方法，我们模拟判定过程
        # 实际项目中，应将判定逻辑提取到 AudioClassifier 的静态方法中
        is_instrumental, final_lang, trigger_step = _apply_rules(
            window_data,
            best_lang,
            best_conf,
            high_conf_ratio,
            active_ratio,
            active_window_ratio,
            main_lang_ratio,
            lang_diversity,
            total_duration,
            classifier,
            mode
        )

        # 映射为标准语种名称
        standard_final_lang = _map_to_standard_lang(final_lang)

        song_copy = song.copy()
        song_copy["reclassify_lang"] = standard_final_lang
        song_copy["reclassify_trigger_step"] = trigger_step
        song_copy["reclassify_is_instrumental"] = is_instrumental
        results.append(song_copy)

    # 恢复参数
    classifier.max_windows = orig_max_windows
    classifier.instrumental_threshold = orig_instrumental_threshold
    classifier.enable_transcribe = orig_enable_transcribe

    return results


def _apply_rules(
    window_data,
    best_lang,
    best_conf,
    high_conf_ratio,
    active_ratio,
    active_window_ratio,
    main_lang_ratio,
    lang_diversity,
    total_duration,
    classifier,
    mode
) -> Tuple[bool, str, str]:
    """
    应用判定规则（模拟 classify_file 中的判定逻辑）
    返回: (is_instrumental, final_lang, trigger_step)
    注意：此版本需与 audio_classifier.py 中的逻辑保持同步
    """
    # 初始化变量
    is_instrumental = False
    trigger_step = ""

    # ========== 步骤1：初步判定 ==========
    if best_lang == "unknown":
        is_instrumental = True
        trigger_step = "步骤1（未知语种）"
    else:
        # 黑名单检查
        if best_lang in classifier.blacklist_langs:
            if (high_conf_ratio >= classifier.high_conf_ratio_exemption and
                    best_conf >= classifier.best_conf_exemption and
                    active_ratio >= classifier.active_ratio_exemption and
                    best_lang in classifier.main_langs):
                trigger_step = "策略7（反否决）"
                logger.info(f"  触发反否决，跳过黑名单惩罚")
            else:
                best_conf *= classifier.penalty_blacklist

        # 基于置信度初步判定
        if best_conf < classifier.instrumental_threshold:
            if total_duration >= 60 and best_conf >= classifier.low_confidence_threshold:
                if lang_diversity > 1 and best_conf < 0.7:
                    is_instrumental = True
                else:
                    is_instrumental = False
            else:
                is_instrumental = True
        else:
            if lang_diversity > 1 and best_conf < 0.7:
                is_instrumental = True
            else:
                is_instrumental = False

    # ========== 步骤2：主次语种占比 ==========
    skip_high_conf_filter = False
    if classifier.enable_aggressive_rules and best_lang in classifier.main_langs:
        if main_lang_ratio >= classifier.main_lang_ratio_threshold and best_conf >= 0.7:
            is_instrumental = False
            skip_high_conf_filter = True
            trigger_step = "步骤2（主次占比）"

    # ========== 步骤3：活动比例辅助 ==========
    if classifier.enable_aggressive_rules and is_instrumental and active_ratio >= 0.85 and best_conf >= 0.5 and best_lang in classifier.main_langs:
        is_instrumental = False
        skip_high_conf_filter = True
        trigger_step = "步骤3（活动辅助）"

    # ========== 步骤4：低置信度高活动跳过过滤 ==========
    if not skip_high_conf_filter and classifier.enable_aggressive_rules and not is_instrumental and active_ratio >= classifier.high_activity_threshold and best_conf >= classifier.low_conf_activity_threshold:
        if main_lang_ratio >= classifier.main_lang_ratio_threshold and best_lang in classifier.main_langs:
            skip_high_conf_filter = True
            logger.info(f"  高活动{active_ratio:.2%}且主语种占比{main_lang_ratio:.2%}，跳过置信度比例过滤")

    # ========== 步骤1豁免 ==========
    if (high_conf_ratio >= classifier.high_conf_ratio_exemption and
            best_conf >= classifier.best_conf_exemption and
            active_ratio >= classifier.active_ratio_exemption and
            best_lang in classifier.main_langs):
        skip_high_conf_filter = True
        if trigger_step:
            trigger_step += "+步骤1（豁免）"
        else:
            trigger_step = "步骤1（豁免）"

    # ========== 步骤5：转录校验（策略测试中未启用，跳过） ==========
    # 策略测试中 enable_transcribe 为 True，但这里没有实际音频，所以跳过

    # ========== 步骤6：高置信度窗口比例过滤 ==========
    if not is_instrumental and high_conf_ratio < classifier.high_conf_ratio_threshold and best_lang in classifier.main_langs and not skip_high_conf_filter:
        is_instrumental = True
        trigger_step = "步骤6（高置信度过滤）"

    # ============================================================
    # ===== 新增：纯音乐兜底逻辑（与 audio_classifier.py 同步） =====
    # 当 best_lang 是黑名单语种且 high_conf_ratio 较高但 best_conf 极低时，判定为纯音乐
    if not is_instrumental and best_lang in classifier.blacklist_langs and not skip_high_conf_filter:
        # 条件：高置信度比例 > 30% 且 最高置信度 < 0.5 且 没有触发任何有效判定步骤
        if high_conf_ratio >= 0.3 and best_conf < 0.5 and not trigger_step:
            is_instrumental = True
            final_lang = "instrumental"
            trigger_step = "纯音乐兜底（黑名单低置信度）"
            logger.info(f"  触发纯音乐兜底：best_lang={best_lang}, best_conf={best_conf:.3f}, high_conf_ratio={high_conf_ratio:.2%}")
    # ============================================================

    # ========== 策略5：采样防堵 ==========
    if not is_instrumental and best_lang in classifier.main_langs and not skip_high_conf_filter:
        total_windows = len(window_data)
        high_conf_indices = [idx for idx, (_, conf, _, _) in enumerate(window_data) if conf >= classifier.instrumental_threshold]
        if len(high_conf_indices) > 0 and len(high_conf_indices) / total_windows <= 0.20:
            first_region = list(range(0, max(1, round(total_windows * 0.2))))
            last_region = list(range(max(0, round(total_windows * 0.8)), total_windows))
            if all(i in first_region or i in last_region for i in high_conf_indices):
                other_confs = [conf for idx, (_, conf, _, _) in enumerate(window_data) if idx not in high_conf_indices]
                if all(c < 0.55 for c in other_confs):
                    is_instrumental = True
                    trigger_step = "策略5（采样防堵）"

    # ========== 策略5扩展：开头/结尾采样专项检测 ==========
    if not is_instrumental and best_lang in classifier.main_langs and not skip_high_conf_filter:
        total_windows = len(window_data)
        if total_windows >= 3:
            high_conf_indices = [idx for idx, (_, conf, _, _) in enumerate(window_data) if conf >= classifier.instrumental_threshold]
            high_conf_ratio_local = len(high_conf_indices) / total_windows
            if len(high_conf_indices) > 0 and classifier.high_conf_ratio_exemption < high_conf_ratio_local <= 0.40:
                first_region = list(range(0, max(1, round(total_windows * 0.2))))
                last_region = list(range(max(0, round(total_windows * 0.8)), total_windows))
                best_idx = max(range(len(window_data)), key=lambda i: window_data[i][1])
                best_in_edge = best_idx in first_region or best_idx in last_region
                if best_in_edge:
                    high_conf_indices_sorted = sorted(high_conf_indices)
                    is_discontinuous = True
                    for i in range(len(high_conf_indices_sorted) - 1):
                        if high_conf_indices_sorted[i + 1] - high_conf_indices_sorted[i] <= 1:
                            is_discontinuous = False
                            break
                    if is_discontinuous:
                        other_confs = [conf for idx, (_, conf, _, _) in enumerate(window_data) if idx not in high_conf_indices]
                        if all(c < 0.55 for c in other_confs):
                            is_instrumental = True
                            trigger_step = "策略5扩展（采样专项检测）"

    # ========== 策略2：其他语种映射 ==========
    final_lang = "unknown"
    if not is_instrumental:
        if best_lang in classifier.other_langs:
            if best_conf >= classifier.other_lang_min_conf and high_conf_ratio >= classifier.other_lang_min_high_conf_ratio:
                final_lang = "other"
                is_instrumental = False
            else:
                is_instrumental = True
                final_lang = "instrumental"
        elif best_lang in classifier.main_langs:
            final_lang = best_lang
        else:
            final_lang = "unknown"
            is_instrumental = False
    else:
        final_lang = "instrumental"

    if is_instrumental or final_lang == "instrumental":
        final_lang = "instrumental"
        is_instrumental = True

    return is_instrumental, final_lang, trigger_step