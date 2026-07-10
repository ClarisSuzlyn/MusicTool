from typing import List, Dict, Tuple
from core.utils.logger_config import get_logger

logger = get_logger(__name__)


def compare_music_and_text(
    music_data: List[Dict[str, str]],
    text_data: List[Dict[str, str]]
) -> Tuple[List[Dict], List[Dict]]:
    """
    比对音乐文件和分类文本的三列信息
    返回: (匹配列表, 不匹配列表)
    匹配级别：文件名匹配 > 歌名+歌手匹配 > 歌名匹配 > 完全不匹配
    """
    # 构建分类文本索引（按文件名）
    text_index = {}
    for item in text_data:
        name = item.get("name", "")
        if name:
            text_index[name] = item

    matched = []
    unmatched = []

    logger.info(f"开始比对：音乐文件 {len(music_data)} 首，分类文本 {len(text_data)} 首")

    for music_item in music_data:
        music_name = music_item.get("name", "")
        music_nss = music_item.get("name_song_singer", "")
        music_song = music_item.get("song_name", "")

        # 查找文本条目
        text_item = None
        match_level = ""

        # ===== 第一级：文件名匹配 =====
        if music_name in text_index:
            text_item = text_index[music_name]
            match_level = "文件名匹配"

        # ===== 第二级：歌名+歌手匹配 =====
        if text_item is None:
            for key, val in text_index.items():
                if val.get("name_song_singer", "") == music_nss:
                    text_item = val
                    match_level = "歌名+歌手匹配"
                    break

        # ===== 第三级：歌名匹配 =====
        if text_item is None:
            for key, val in text_index.items():
                if val.get("song_name", "") == music_song:
                    text_item = val
                    match_level = "歌名匹配"
                    break

        # ===== 完全不匹配 =====
        if text_item is None:
            unmatched.append({
                "music_item": music_item,
                "text_item": None,
                "match_level": "完全不匹配",
                "music_name": music_name,
                "music_nss": music_nss,
                "music_song": music_song,
                "text_nss": "",
                "text_song": "",
                "text_name": "",
            })
            continue

        # 记录匹配结果
        text_nss = text_item.get("name_song_singer", "")
        text_song = text_item.get("song_name", "")
        text_name = text_item.get("name", "")

        matched.append({
            "music_item": music_item,
            "text_item": text_item,
            "match_level": match_level,
            "music_name": music_name,
            "music_nss": music_nss,
            "music_song": music_song,
            "text_nss": text_nss,
            "text_song": text_song,
            "text_name": text_name,
        })

    logger.info(f"比对完成：匹配 {len(matched)} 首，不匹配 {len(unmatched)} 首")

    # 统计匹配级别
    level_counts = {}
    for item in matched:
        level = item.get("match_level", "未知")
        level_counts[level] = level_counts.get(level, 0) + 1

    logger.info("匹配级别统计：")
    for level, count in sorted(level_counts.items()):
        logger.info(f"  {level}: {count} 首")

    # 打印不匹配详情
    if unmatched:
        logger.info("不匹配歌曲详情：")
        for idx, item in enumerate(unmatched, 1):
            logger.info(f"  {idx}. {item['music_name']}")
            logger.info(f"     音乐文件: 歌名+歌手={item['music_nss']}, 歌名={item['music_song']}")
            logger.info(f"     匹配级别: {item['match_level']}")

    return matched, unmatched


def export_diagnostic_report(
    matched: List[Dict],
    unmatched: List[Dict],
    output_path: str,
    export_only_unmatched: bool = True
):
    """导出诊断报告（CSV格式）"""
    import csv

    if export_only_unmatched:
        data_to_export = unmatched
    else:
        data_to_export = matched + unmatched

    if not data_to_export:
        with open(output_path, "w", encoding="utf-8-sig", newline="") as f:
            f.write("无数据")
        return

    with open(output_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([
            "音乐文件_文件名",
            "音乐文件_歌名+歌手",
            "音乐文件_歌名",
            "分类文本_文件名",
            "分类文本_歌名+歌手",
            "分类文本_歌名",
            "匹配级别"
        ])

        for item in data_to_export:
            writer.writerow([
                item.get("music_name", ""),
                item.get("music_nss", ""),
                item.get("music_song", ""),
                item.get("text_name", ""),
                item.get("text_nss", ""),
                item.get("text_song", ""),
                item.get("match_level", "未知"),
            ])


def export_diagnostic_markdown(
    matched: List[Dict],
    unmatched: List[Dict],
    export_only_unmatched: bool = True
) -> str:
    """导出诊断报告（Markdown表格）"""
    if export_only_unmatched:
        data_to_export = unmatched
    else:
        data_to_export = matched + unmatched

    if not data_to_export:
        return "无数据"

    lines = [
        "## 匹配诊断报告\n",
        "| 音乐文件_文件名 | 音乐文件_歌名+歌手 | 音乐文件_歌名 | 分类文本_文件名 | 分类文本_歌名+歌手 | 分类文本_歌名 | 匹配级别 |",
        "|:---|:---|:---|:---|:---|:---|:---|"
    ]

    for item in data_to_export:
        lines.append(
            f"| {item.get('music_name', '')[:30]} | "
            f"{item.get('music_nss', '')} | "
            f"{item.get('music_song', '')} | "
            f"{item.get('text_name', '')[:30]} | "
            f"{item.get('text_nss', '')} | "
            f"{item.get('text_song', '')} | "
            f"{item.get('match_level', '')} |"
        )

    matched_count = len(matched)
    unmatched_count = len(unmatched)
    lines.append(f"\n**汇总**：匹配 {matched_count} 首，不匹配 {unmatched_count} 首")
    return "\n".join(lines)

def export_text_parse_result(text_data: List[Dict], folder_path: str, output_path: str):
    """
    导出分类文本解析结果（全部数据，用于搜索和分析）
    """
    if not text_data:
        with open(output_path, "w", encoding="utf-8") as f:
            f.write("无数据")
        return

    import time
    from datetime import datetime

    with open(output_path, "w", encoding="utf-8") as f:
        # 头部信息
        f.write("=" * 70 + "\n")
        f.write("分类文本解析结果\n")
        f.write(f"导出时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"文件夹: {folder_path}\n")
        f.write(f"总歌曲数: {len(text_data)} 首\n")
        f.write("=" * 70 + "\n\n")

        # 数据内容
        for idx, item in enumerate(text_data, 1):
            f.write(f"【{idx}】\n")
            f.write(f"  文件名: {item.get('name', '')}\n")
            f.write(f"  歌名+歌手: {item.get('name_song_singer', '')}\n")
            f.write(f"  歌名: {item.get('song_name', '')}\n")
            f.write(f"  歌手: {item.get('singer', '')}\n")
            f.write("\n")