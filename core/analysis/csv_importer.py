import csv
import re
from typing import List, Dict, Optional
from core.utils.logger_config import get_logger

logger = get_logger(__name__)


def parse_window_data(window_data_str: str) -> List[tuple]:
    """
    从CSV中解析窗口数据
    输入: "1:0.0s|zh|0.987|0.1615,2:65.6s|zh|0.997|0.1622,..."
    输出: [(lang, conf, rms, offset), ...]
    """
    if not window_data_str or window_data_str.strip() == "":
        return []

    result = []
    parts = window_data_str.split(",")
    for part in parts:
        part = part.strip()
        if not part:
            continue
        # 格式: "1:0.0s|zh|0.987|0.1615"
        match = re.match(r'(\d+):([\d.]+s)\|([a-z]+)\|([\d.]+)\|([\d.]+)', part)
        if match:
            idx = int(match.group(1))
            offset_str = match.group(2).replace('s', '')
            offset = float(offset_str)
            lang = match.group(3)
            conf = float(match.group(4))
            rms = float(match.group(5))
            result.append((lang, conf, rms, offset))
        else:
            # 尝试另一种格式: "0.0s|zh|0.987|0.1615"（没有序号）
            match = re.match(r'([\d.]+s)\|([a-z]+)\|([\d.]+)\|([\d.]+)', part)
            if match:
                offset_str = match.group(1).replace('s', '')
                offset = float(offset_str)
                lang = match.group(2)
                conf = float(match.group(3))
                rms = float(match.group(4))
                result.append((lang, conf, rms, offset))

    return result


def parse_lang_distribution(lang_dist_str: str) -> Dict[str, int]:
    """解析语种分布字符串: {'zh': 4, 'en': 1} → {'zh': 4, 'en': 1}"""
    if not lang_dist_str or lang_dist_str.strip() == "":
        return {}
    try:
        # 尝试用 eval 安全解析
        import ast
        return ast.literal_eval(lang_dist_str)
    except:
        return {}


def parse_percentage(val: str) -> float:
    """解析百分比字符串: '89.06%' → 0.8906"""
    if not val or val.strip() == "":
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    val_str = str(val).strip().replace('%', '')
    try:
        return float(val_str) / 100.0
    except:
        return 0.0


def import_from_csv(file_path: str) -> List[Dict]:
    """
    从CSV文件导入数据，还原窗口数据
    返回: 歌曲数据列表，每个元素包含所有原始字段 + 还原的 window_data
    """
    result = []
    with open(file_path, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            # 还原窗口数据
            window_data_str = row.get("window_data", "")
            window_data = parse_window_data(window_data_str)

            # 还原语种分布
            lang_dist = parse_lang_distribution(row.get("lang_distribution", ""))

            # 构建歌曲数据（包含所有字段）
            song_data = {
                "name": row.get("name", ""),
                "singer": row.get("singer", ""),
                "duration": float(row.get("duration", 0)) if row.get("duration") else 0.0,
                "active_ratio": parse_percentage(row.get("active_ratio", "0")),
                "active_window_ratio": parse_percentage(row.get("active_window_ratio", "0")),
                "window_count": int(row.get("window_count", 0)) if row.get("window_count") else 0,
                "window_data": window_data,
                "lang_distribution": lang_dist,
                "lang_diversity": int(row.get("lang_diversity", 0)) if row.get("lang_diversity") else 0,
                "high_conf_ratio": parse_percentage(row.get("high_conf_ratio", "0")),
                "best_lang": row.get("best_lang", ""),
                "best_conf": float(row.get("best_conf", 0)) if row.get("best_conf") else 0.0,
                "main_lang_ratio": parse_percentage(row.get("main_lang_ratio", "0")),
                "transcribe_text": row.get("transcribe_text", ""),
                "transcribe_length": int(row.get("transcribe_length", 0)) if row.get("transcribe_length") else 0,
                "classify_lang": row.get("classify_lang", ""),
                "correct_lang": row.get("correct_lang", "unknown"),
                "is_wrong": row.get("is_wrong", "否") == "是",
                "wrong_type": row.get("wrong_type", ""),
                "source": row.get("source", "mode3"),
                "path": row.get("path", ""),
                # ===== 新增：清洗字段 =====
                "cleaned_name": row.get("cleaned_name", ""),
                "cleaned_singer": row.get("cleaned_singer", ""),
                "cleaned_name_song_singer": row.get("cleaned_name_song_singer", ""),
                "correct_cleaned_name": row.get("correct_cleaned_name", ""),
                "correct_cleaned_singer": row.get("correct_cleaned_singer", ""),
                "correct_cleaned_name_song_singer": row.get("correct_cleaned_name_song_singer", ""),
                "match_key_used": row.get("match_key_used", ""),
            }
            result.append(song_data)

    logger.info(f"从CSV导入 {len(result)} 首歌曲")

    # ===== 新增：统计窗口数分布 =====
    if result:
        window_counts = {}
        for song in result:
            wc = song.get("window_count", 0)
            window_counts[wc] = window_counts.get(wc, 0) + 1
        logger.info(f"窗口数分布：{window_counts}")
        # 判断数据表类型
        if 5 in window_counts and len(window_counts) == 1:
            logger.info("数据表类型：模式3（5窗口）")
        elif 8 in window_counts and len(window_counts) == 1:
            logger.info("数据表类型：模式4（8窗口）")
        elif len(window_counts) > 1:
            logger.info("数据表类型：合并（混合窗口）")
        else:
            logger.info(f"数据表类型：未知（窗口数 {list(window_counts.keys())}）")
    # =================================

    return result