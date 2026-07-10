import csv
from typing import List


def _format_window_data(window_data) -> str:
    """
    将窗口数据格式化为紧凑字符串
    输入: [(lang, conf, rms, offset), ...]
    输出: "1:0.0s|zh|0.976|0.1159,2:55.6s|zh|0.997|0.2481,..."
    """
    if not window_data:
        return ""
    parts = []
    for idx, (lang, conf, rms, offset) in enumerate(window_data, 1):
        parts.append(f"{idx}:{offset:.1f}s|{lang}|{conf:.3f}|{rms:.4f}")
    return ",".join(parts)


def _format_lang_distribution(lang_dist) -> str:
    """格式化语种分布: {'zh': 5} → '{zh:5}'"""
    if not lang_dist:
        return ""
    return str(lang_dist)


def _format_bool(value) -> str:
    """格式化布尔值: True → '是', False → '否'"""
    if value is None:
        return ""
    return "是" if value else "否"


def _format_value(value):
    """通用格式化"""
    if value is None:
        return ""
    return value


def export_to_csv(data: List[dict], output_path: str, include_path: bool = False):
    """
    导出CSV
    include_path: 是否包含path列，默认False（隐藏）
    """
    if not data:
        return

    # 定义字段顺序
    fields = [
        "name",                 # 1. 文件名
        "singer",               # 2. 歌手
        "duration",             # 3. 时长
        "active_ratio",         # 4. 活动比例
        "active_window_ratio",  # 5. 活跃窗口比例
        "window_count",         # 6. 窗口数
        "window_data",          # 7. 窗口数据（合并格式）
        "lang_distribution",    # 8. 语种分布
        "lang_diversity",       # 9. 语种多样性
        "high_conf_ratio",      # 10. 高置信度比例
        "best_lang",            # 11. 最佳语种
        "best_conf",            # 12. 最高置信度
        "main_lang_ratio",      # 13. 主次语种占比
        "trigger_step",         # 14. 触发步骤
        "transcribe_triggered", # 15. 是否触发转录
        "transcribe_text",      # 16. 转录内容
        "transcribe_length",    # 17. 转录长度
        # ===== 新增：清洗后字段 =====
        "cleaned_name",         # 18. 分类结果-歌名（清洗后）
        "cleaned_singer",       # 19. 分类结果-歌手（清洗后）
        "cleaned_name_song_singer",  # 20. 分类结果-歌名+歌手（清洗后）
        "correct_cleaned_name", # 21. 正确文本-歌名（清洗后）
        "correct_cleaned_singer", # 22. 正确文本-歌手（清洗后）
        "correct_cleaned_name_song_singer",  # 23. 正确文本-歌名+歌手（清洗后）
        "match_key_used",       # 24. 匹配级别
        # ==========================
        "classify_lang",        # 25. 最终判定
        "source",               # 26. 来源（mode3/mode4）
        "elapsed_time",         # 27. 耗时
        "correct_lang",         # 28. 正确语种
        "is_wrong",             # 29. 是否误判
        "wrong_type",           # 30. 误判类型
    ]

    # 如果 include_path=True，追加path列
    fields = fields + (["path"] if include_path else [])

    # 处理数据，格式化特殊字段
    processed_data = []
    for row in data:
        processed_row = row.copy()

        # 格式化窗口数据
        processed_row["window_data"] = _format_window_data(row.get("window_data", []))
        processed_row["lang_distribution"] = _format_lang_distribution(row.get("lang_distribution", {}))
        processed_row["transcribe_triggered"] = _format_bool(row.get("transcribe_triggered", False))
        processed_row["is_wrong"] = _format_bool(row.get("is_wrong", False))

        # 格式化百分比字段
        for key in ["active_ratio", "active_window_ratio", "high_conf_ratio", "main_lang_ratio"]:
            val = row.get(key, "")
            if isinstance(val, (int, float)):
                processed_row[key] = f"{val * 100:.2f}%"
            else:
                processed_row[key] = val

        # 格式化其他可能为None的字段
        for key in ["duration", "window_count", "lang_diversity", "best_conf", "transcribe_length", "elapsed_time"]:
            processed_row[key] = _format_value(row.get(key, ""))

        # 确保清洗后字段存在
        for key in ["cleaned_name", "cleaned_singer", "cleaned_name_song_singer",
                    "correct_cleaned_name", "correct_cleaned_singer",
                    "correct_cleaned_name_song_singer", "match_key_used"]:
            processed_row[key] = row.get(key, "")

        processed_data.append(processed_row)

    with open(output_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for row in processed_data:
            writer.writerow({k: row.get(k, "") for k in fields})


def export_to_markdown(data: List[dict]) -> str:
    """生成Markdown表格"""
    if not data:
        return "无数据"

    # 统计
    total = len(data)
    wrong_count = sum(1 for d in data if d.get("is_wrong", False))

    # 表头（增加清洗后字段的展示）
    header = "| 序号 | 歌曲名 | 歌手 | 清洗后歌名 | 清洗后歌手 | 匹配级别 | 最终判定 | 正确语种 | 是否误判 | 误判类型 |"
    sep = "|:---|:---|:---|:---|:---|:---|:---|:---|:---|:---|"
    lines = [header, sep]

    # 按"误判优先"排序
    sorted_data = sorted(data, key=lambda x: (not x.get("is_wrong", False), x.get("name", "")))

    for idx, row in enumerate(sorted_data, 1):
        name = row.get("name", "")[:20]
        singer = row.get("singer", "")[:12]
        clean_name = row.get("cleaned_name", "")[:15]
        clean_singer = row.get("cleaned_singer", "")[:12]
        match_key = row.get("match_key_used", "")
        classify = row.get("classify_lang", "")
        correct = row.get("correct_lang", "")
        is_wrong = "❌" if row.get("is_wrong", False) else "✅"
        wrong_type = row.get("wrong_type", "")[:12]

        lines.append(
            f"| {idx} | {name} | {singer} | {clean_name} | {clean_singer} | {match_key} | {classify} | {correct} | {is_wrong} | {wrong_type} |"
        )

    summary = f"\n**汇总**：总计 {total} 首，误判 {wrong_count} 首，准确率 {((total - wrong_count) / total * 100):.2f}%\n"
    return "\n".join(lines) + summary