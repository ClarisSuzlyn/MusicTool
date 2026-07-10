import re
from dataclasses import dataclass
from core.utils.config_loader import get_config
from core.utils.logger_config import get_logger
logger = get_logger(__name__)

# 各语言字符正则
JAPANESE_PATTERN = re.compile(r'[\u3040-\u309F\u30A0-\u30FF]')
KOREAN_PATTERN = re.compile(r'[\uAC00-\uD7AF\u1100-\u11FF]')
CHINESE_PATTERN = re.compile(r'[\u4e00-\u9fff]')


@dataclass
class NameClassifyResult:
    """文件名分类结果"""
    lang: str  # chinese/japanese/korean/english/instrumental/unknown
    confidence: int  # 0-100 置信度
    need_audio_check: bool  # 是否需要进入音频二次校验


def _count_chars(pattern, text):
    """统计匹配的字符数量"""
    return len(pattern.findall(text))


def classify_audio_by_name(file_info: dict) -> NameClassifyResult:
    """
    基于文件名的粗分类，带置信度与校验标记
    规则：只有极强特征才标记高置信度，其余全部进入音频校验
    """
    # 合并所有文本并转小写
    full_text = f"{file_info['name']} {file_info['title']} {file_info['singer']}".lower().strip()
    clean_text = re.sub(r'[^\w\u4e00-\u9fff\u3040-\u309F\u30A0-\u30FF\uAC00-\uD7AF\s]', '', full_text)

    # ============================================================
    # 新增：白名单检查（优先级最高）
    # ============================================================
    config = get_config()
    whitelist_cfg = config.get("whitelist", {})
    mode = whitelist_cfg.get("mode", "exact_first")
    exact_songs = whitelist_cfg.get("exact_songs", [])
    fuzzy_keywords = whitelist_cfg.get("fuzzy_keywords", [])

    # 统一转为小写，便于不区分大小写匹配
    name_lower = file_info['name'].lower()

    def match_exact():
        for song in exact_songs:
            if song in name_lower:  # 注意：这里不需要 .lower()，因为 song 已经是小写
                return True
        return False

    def match_fuzzy():
        for kw in fuzzy_keywords:
            if kw in name_lower:
                return True
        return False

    if mode == "exact_only":
        if match_exact():
            return NameClassifyResult(lang="chinese", confidence=100, need_audio_check=False)
    elif mode == "fuzzy_only":
        if match_fuzzy():
            return NameClassifyResult(lang="chinese", confidence=100, need_audio_check=False)
    else:  # exact_first (默认)
        if match_exact():
            return NameClassifyResult(lang="chinese", confidence=100, need_audio_check=False)
        if match_fuzzy():
            return NameClassifyResult(lang="chinese", confidence=100, need_audio_check=False)

    # ============================================================
    # 新增：BGM/伴奏/Instrumental 精确匹配（独立标记）
    # ============================================================
    instr_keywords = config.get("instrumental_keywords", [])
    for marker in instr_keywords:
        if marker.lower() in name_lower:
            return NameClassifyResult(lang="instrumental", confidence=100, need_audio_check=False)

    # 原有的纯音乐关键词保留作为兜底（兼容没有括号标记的）
    # 但为了避免误伤，只保留强特征词（纯音乐、无人声等）
    fallback_instr = ["纯音乐", "无人声", "纯音", "演奏版", "钢琴版", "纯享版", "off vocal", "off-vocal", "instrumental", "伴奏"]
    for kw in fallback_instr:
        if kw in full_text:
            return NameClassifyResult(lang="instrumental", confidence=95, need_audio_check=False)

    # ============================================================
    # 原有语言字符统计逻辑
    # ============================================================
    jp_count = _count_chars(JAPANESE_PATTERN, clean_text)
    kr_count = _count_chars(KOREAN_PATTERN, clean_text)
    cn_count = _count_chars(CHINESE_PATTERN, clean_text)
    total_len = len(clean_text.replace(" ", "")) if clean_text else 1

    # 日语：假名数量≥2 且 无中文汉字 → 高置信
    if jp_count >= 2 and cn_count == 0:
        return NameClassifyResult(lang="japanese", confidence=92, need_audio_check=False)
    # 日语：有假名但同时有中文 → 低置信，需音频校验
    if jp_count >= 2 and cn_count > 0:
        return NameClassifyResult(lang="japanese", confidence=55, need_audio_check=True)

    # 韩语：存在谚文 且 无中文 → 高置信
    if kr_count > 0 and cn_count == 0:
        return NameClassifyResult(lang="korean", confidence=95, need_audio_check=False)
    # 韩语：有谚文且有中文 → 低置信
    if kr_count > 0 and cn_count > 0:
        return NameClassifyResult(lang="korean", confidence=55, need_audio_check=True)

    # 中文：中文字符占比>30% 且 无日韩文字 → 中置信（需校验）
    if cn_count / total_len > 0.3 and jp_count == 0 and kr_count == 0:
        return NameClassifyResult(lang="chinese", confidence=65, need_audio_check=True)

    # 全英文/数字 → 低置信（强制校验）
    if re.match(r'^[a-z0-9\s\W]+$', clean_text):
        return NameClassifyResult(lang="english", confidence=50, need_audio_check=True)

    # 未分类 → 强制校验
    return NameClassifyResult(lang="unknown", confidence=30, need_audio_check=True)


# 兼容原有接口
def classify_audio(file_info: dict) -> str:
    return classify_audio_by_name(file_info).lang