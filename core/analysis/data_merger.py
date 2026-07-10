from core.utils.logger_config import get_logger
logger = get_logger(__name__)


def merge_with_correct(classify_result, correct_result):
    """
    合并分类结果和正确分类，标注误判
    匹配优先级：文件名（原始大小写） → 歌名+歌手（清洗后小写） → 歌名（清洗后小写）
    返回的每个item包含：
        - 分类结果的所有字段
        - classify_lang: 分类语种
        - correct_lang: 正确语种
        - is_wrong: 是否误判
        - wrong_type: 误判类型
        - match_key_used: 匹配级别（文件名匹配/歌名+歌手匹配/歌名匹配/未匹配）
        - cleaned_name: 分类结果的歌名（清洗后）
        - cleaned_singer: 分类结果的歌手（清洗后）
        - cleaned_name_song_singer: 分类结果的歌名+歌手（清洗后）
        - correct_cleaned_name: 正确文本的歌名（清洗后，匹配成功时有值）
        - correct_cleaned_singer: 正确文本的歌手（清洗后，匹配成功时有值）
        - correct_cleaned_name_song_singer: 正确文本的歌名+歌手（清洗后，匹配成功时有值）
    """
    # 构建正确分类索引（三种键）
    # 同时构建条目映射，用于获取匹配后的清洗字段
    correct_index = {}
    correct_entry_map = {}  # 键 -> 条目本身

    for lang, songs in correct_result.items():
        for song in songs:
            # 键1：完整文件名（原始大小写）
            key1 = song.get("name", "").strip()
            if key1 and key1 not in correct_index:
                correct_index[key1] = lang
                correct_entry_map[key1] = song

            # 键2：歌名|歌手（清洗后）
            key2 = song.get("name_song_singer", "").strip()
            if key2 and key2 not in correct_index:
                correct_index[key2] = lang
                correct_entry_map[key2] = song

            # 键3：歌名（清洗后）
            key3 = song.get("clean_name", "").strip()
            if key3 and key3 not in correct_index:
                correct_index[key3] = lang
                correct_entry_map[key3] = song

    logger.info(f"正确分类索引构建完成，共 {len(correct_index)} 个键")

    merged = {"correct": [], "wrong": [], "all": []}

    for classify_lang, songs in classify_result.items():
        if not songs:
            continue
        logger.info(f"处理分类结果：{classify_lang}，共 {len(songs)} 首")

        for song in songs:
            # 获取分类结果的各种键
            name = song.get("name", "").strip()
            clean_name = song.get("clean_name", "").strip()
            singer = song.get("singer", "").strip()

            # 构建歌名|歌手（清洗后）
            name_song_singer = f"{clean_name}|{singer}" if clean_name and singer else clean_name

            correct_lang = "unknown"
            match_key_used = "未匹配"
            correct_entry = None

            # ===== 第一级：完整文件名（原始大小写） =====
            if name:
                if name in correct_index:
                    correct_lang = correct_index[name]
                    match_key_used = "文件名匹配"
                    correct_entry = correct_entry_map.get(name)

            # ===== 第二级：歌名|歌手（清洗后） =====
            if correct_lang == "unknown" and name_song_singer:
                if name_song_singer in correct_index:
                    correct_lang = correct_index[name_song_singer]
                    match_key_used = "歌名+歌手匹配"
                    correct_entry = correct_entry_map.get(name_song_singer)

            # ===== 第三级：歌名（清洗后） =====
            if correct_lang == "unknown" and clean_name:
                if clean_name in correct_index:
                    correct_lang = correct_index[clean_name]
                    match_key_used = "歌名匹配"
                    correct_entry = correct_entry_map.get(clean_name)

            # 如果所有匹配都失败，记录一条警告
            if correct_lang == "unknown":
                logger.warning(f"  ❌ 所有匹配方式都失败: name='{name}', clean_name='{clean_name}', singer='{singer}'")
            else:
                logger.info(f"  ✅ {match_key_used}: '{name}' → {correct_lang}")

            # 提取正确文本的清洗后字段
            correct_cleaned_name = ""
            correct_cleaned_singer = ""
            correct_cleaned_name_song_singer = ""

            if correct_entry:
                correct_cleaned_name = correct_entry.get("clean_name", "")
                correct_cleaned_singer = correct_entry.get("singer", "")
                correct_cleaned_name_song_singer = correct_entry.get("name_song_singer", "")

            is_wrong = (correct_lang != "unknown" and classify_lang != correct_lang)

            item = {
                **song,
                # 分类结果的清洗后字段
                "cleaned_name": clean_name,
                "cleaned_singer": singer,
                "cleaned_name_song_singer": name_song_singer,
                # 正确文本的清洗后字段
                "correct_cleaned_name": correct_cleaned_name,
                "correct_cleaned_singer": correct_cleaned_singer,
                "correct_cleaned_name_song_singer": correct_cleaned_name_song_singer,
                # 匹配级别
                "match_key_used": match_key_used,
                # 分类结果和正确结果
                "classify_lang": classify_lang,
                "correct_lang": correct_lang,
                "is_wrong": is_wrong,
                "wrong_type": get_wrong_type(classify_lang, correct_lang)
            }
            merged["all"].append(item)
            if is_wrong:
                merged["wrong"].append(item)
            else:
                merged["correct"].append(item)

    logger.info(f"合并完成：总 {len(merged['all'])} 首，误判 {len(merged['wrong'])} 首")
    return merged


def get_wrong_type(classify_lang: str, correct_lang: str) -> str:
    """
    生成误判类型描述，统一为：{前缀}（{正确语种}√ → {错误分类}×）
    方向：正确语种 → 错误分类（即“正确是X，但被误判成了Y”）
    """
    if correct_lang == "unknown":
        return "未分类"
    if classify_lang == correct_lang:
        return "正确"

    # 正确语种 = correct_lang，错误分类 = classify_lang
    # 显示为：正确√ → 错误×
    correct_display = _get_display_name(correct_lang)
    wrong_display = _get_display_name(classify_lang)

    # 判断误判类型
    if classify_lang == "instrumental" and correct_lang != "instrumental":
        prefix = "漏判"
    elif correct_lang == "instrumental" and classify_lang != "instrumental":
        prefix = "错判"
    else:
        prefix = "语种误判"

    return f"{prefix}（{correct_display}√ → {wrong_display}×）"


def _get_display_name(lang: str) -> str:
    """获取语种显示名称"""
    display_map = {
        "chinese": "中文",
        "japanese": "日语",
        "korean": "韩语",
        "english": "英语",
        "instrumental": "纯音乐",
        "other": "其他",
        "unknown": "未分类"
    }
    # 如果 lang 是标准名称，直接映射
    if lang in display_map:
        return display_map[lang]
    # 如果 lang 已经是中文名称（如"中文"），直接返回
    if lang in display_map.values():
        return lang
    return lang