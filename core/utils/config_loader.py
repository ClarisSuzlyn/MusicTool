import logging
import os
import sys
import yaml
from core.utils.path_utils import normalize_path

from core.utils.logger_config import get_logger
logger = get_logger(__name__)

# ============================================================
# 0. 资源路径适配函数（与 main.py 保持一致）
# ============================================================
def get_resource_path(relative_path: str) -> str:
    """
    获取资源的绝对路径，兼容开发环境和 PyInstaller 打包环境。
    开发环境：返回项目根目录下的相对路径
    打包环境：返回 sys._MEIPASS 临时目录下的路径
    """
    if getattr(sys, 'frozen', False):
        # 打包后：资源在 sys._MEIPASS 目录下
        base_path = sys._MEIPASS
    else:
        # 开发环境：使用当前文件所在目录的父目录（项目根目录）
        # config_loader.py 在 core/utils/ 下，需要向上两级到项目根目录
        base_path = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base_path, relative_path)


# 默认配置（所有策略参数均已包含）
DEFAULT_CONFIG = {
    # ============================================================
    # 1. 路径配置
    # ============================================================
    "kugou_exe_path": "",                           # 酷狗音乐客户端安装路径（用于播放KGG缓存）
    "split_file_limit": 300,                        # 分片分类时每个文件夹存放的最大文件数
    "last_source_music_dir": "",                    # 上次选择的源音乐文件夹路径（记忆功能）
    "last_decode_output_dir": "",                   # 上次解码输出文件夹路径（记忆功能）
    "general_trans_output_dir": "./convert_output", # 通用格式转换的输出目录

    # ============================================================
    # 2. 模型下载管理
    # ============================================================
    "downloaded_models": [],                        # 已下载的Whisper模型列表（base/small）

    # ============================================================
    # 3. 首页侧边栏标语配置
    # ============================================================
    "home_quotes": [
        # 本地备用语句（联网失败或禁用联网时使用）
        "希望更好的明天",
        "音乐让生活更美好",
        "用心聆听每一首歌",
        "MusicTool 伴你左右",
        "整理音乐，整理心情",
        "每一天都是新的开始",
        "音乐是心灵的良药",
        "用音乐传递温暖",
        "坚持热爱，奔赴山海",
        "简单生活，快乐音乐",
        "不忘初心，方得始终",
        "梦想在音乐中绽放"
    ],
    "enable_online_quote": True,                    # 是否启用联网获取语录（true=联网获取，false=仅使用本地语句）

    # ============================================================
    # 4. 歌曲分类配置
    # ============================================================
    "classify": {
        "model": "small",                           # Whisper 模型：small（推荐，准确率高）/ base（体积小，速度快）
        "device": "auto"                            # 运算设备：auto（自动检测）/ cuda（GPU加速）/ cpu（仅CPU）
    },

    # ============================================================
    # 5. 语种列表配置
    # ============================================================
    "language": {
        # 主要语种（有词歌曲的识别目标）
        "main_langs": ["zh", "ja", "ko", "en"],
        # 黑名单语种（纯音乐常见的误识别语种，应用惩罚系数）
        "blacklist_langs": ["km", "sn", "jw", "si", "br", "nn"],
        # 其他语种（识别后归入"其他歌曲"分类）
        "other_langs": ["vi", "fr", "la", "es", "ru"]
    },

    # ============================================================
    # 6. 白名单配置（文件名强覆盖）
    # ============================================================
    "whitelist": {
        # 匹配模式：
        #   exact_first - 精确匹配优先，再模糊匹配（推荐）
        #   exact_only  - 仅精确匹配
        #   fuzzy_only  - 仅模糊匹配
        "mode": "exact_first",
        # 精确匹配歌曲列表（完全匹配歌名，直接判定为中文）
        "exact_songs": [
            "义勇军进行曲", "光荣啊中国共青团", "我们是共产主义接班人",
            "国际歌", "中国人民解放军军歌", "三大纪律八项注意",
            "强军战歌", "我们从古田再出发", "我是一个兵",
            "人民海军向前进", "我爱祖国的蓝天", "第二炮兵进行曲",
            "武警之歌", "抗日军政大学校歌", "东方红",
            "没有共产党就没有新中国", "八月桂花遍地开", "大刀进行曲",
            "游击队歌", "保卫黄河", "团结就是力量",
            "延安颂", "南泥湾", "歌唱二小放牛郎",
            "中国人民志愿军战歌", "英雄赞歌", "我的祖国",
            "歌唱祖国", "我和我的祖国", "我爱你中国",
            "今天是你的生日中国", "长江之歌", "长城长",
            "爱我中华", "我的中国心", "春天的故事",
            "走进新时代", "唱支山歌给党听", "江山",
            "不忘初心", "万疆", "为了谁",
            "小白杨", "十五的月亮", "咱当兵的人"
        ],
        # 模糊关键词列表（包含关键词即匹配）
        "fuzzy_keywords": [
            "国歌", "义勇军", "解放军", "军歌", "强军",
            "武警", "志愿军", "八路军", "新四军", "红军",
            "长征", "抗战", "抗美援朝", "少先队", "共青团",
            "团歌", "队歌", "红歌", "祖国", "建党",
            "人民军队", "古田", "三大纪律"
        ]
    },

    # ============================================================
    # 7. 纯音乐/伴奏关键词（文件名匹配，直接判定为纯音乐）
    # ============================================================
    "instrumental_keywords": [
        "(BGM)", "[BGM]", "（BGM）",
        "(伴奏)", "[伴奏]", "（伴奏）",
        "(Instrumental)", "[Instrumental]", "（Instrumental）"
    ],

    # ============================================================
    # 8. 判定阈值配置（影响分类准确率的核心参数）
    # ============================================================
    "thresholds": {
        # 高置信度窗口比例阈值（步骤6：低于此值判纯音乐）
        "high_conf_ratio_threshold": 0.3,
        # 豁免阈值（策略1：high_conf ≥ 此值 且 best_conf ≥ 0.7 且 active ≥ 95% 时跳过步骤6）
        "high_conf_ratio_exemption": 0.25,
        # 豁免最低置信度（策略1：最佳窗口置信度 ≥ 此值）
        "best_conf_exemption": 0.7,
        # 豁免最低活动比例（策略1：整体活动比例 ≥ 此值）
        "active_ratio_exemption": 0.95,
        # 黑名单惩罚系数（blacklist_langs 命中时，best_conf 乘以该系数）
        "penalty_blacklist": 0.4,
        # 主次语种占比阈值（步骤2：主语种窗口占比 ≥ 此值 且 best_conf ≥ 0.7 时强制判定有人声）
        "main_lang_ratio_threshold": 0.6,
        # 低置信度活动阈值（步骤4：best_conf ≥ 此值 且 active ≥ 98% 时跳过过滤）
        "low_conf_activity_threshold": 0.6,
        # 高活动阈值（步骤4：active_ratio ≥ 此值 时触发高活动判断）
        "high_activity_threshold": 0.98,
        # 置信度阈值（窗口置信度 ≥ 此值 视为"高置信度窗口"）
        "instrumental_threshold": 0.6,
        # 低置信度阈值（低于此值视为不可靠）
        "low_confidence_threshold": 0.3,
        # 其他语种最低置信度（识别为 other_langs 所需的最低置信度）
        "other_lang_min_conf": 0.6,
        # 其他语种最低高置信度比例（识别为 other_langs 所需的最低高置信度窗口比例）
        "other_lang_min_high_conf_ratio": 0.6,
        # 转录触发阈值（best_conf ≥ 此值时触发转录校验）
        "transcribe_threshold": 0.7,
        # 转录文本长度阈值（转录文本长度 ≥ 此值 视为有效人声）
        "text_len_threshold": 3,
        # 纯音乐兜底：黑名单语种 + high_conf ≥ 此值 + best_conf < fallback_max_best_conf → 判纯音乐
        "fallback_min_high_conf_ratio": 0.3,
        "fallback_max_best_conf": 0.5,
    },

    # ============================================================
    # 9. 窗口参数配置
    # ============================================================
    "window": {
        # 单窗口时长（秒）
        "window_duration": 30.0,
        # 模式3最大窗口数
        "max_windows": 5,
        # 模式4（复核模式）窗口数
        "enhanced_max_windows": 8,
        # 模式4纯音乐判定阈值（窗口置信度 ≥ 此值 计入高置信度）
        "enhanced_instrumental_threshold": 0.55,
        # 短时长歌曲阈值（秒）：< 此值视为短时长歌曲
        "short_song_duration": 60,
        # 短时长歌曲窗口数（20~60秒歌曲固定使用此窗口数）
        "short_song_windows": 3,
        # 短时长歌曲阈值（窗口数少时，阈值降至 20%）
        "short_song_threshold": 0.2,
        # 超短时长阈值（秒）：< 此值视为超短歌曲，仅用单窗口
        "ultra_short_duration": 20
    },

    # ============================================================
    # 10. 能量检测阈值
    # ============================================================
    "energy_threshold": 0.005,              # 音频帧能量阈值（低于此值视为静音/无效帧）
    "active_ratio_threshold": 0.20,         # 整体活动比例阈值（低于此值直接判纯音乐）
    "active_window_ratio_threshold": 0.30,  # 活跃窗口比例阈值（低于此值直接判纯音乐）
}

_config_cache = None


def get_config_path():
    """
    获取 config.yaml 的路径（适配打包环境）
    使用 get_resource_path 统一管理
    """
    return get_resource_path("config.yaml")


def load_config():
    """加载配置，若不存在或为空则创建默认配置"""
    global _config_cache
    if _config_cache is not None:
        return _config_cache

    config_path = get_config_path()
    logger.info(f"配置文件路径: {normalize_path(config_path)}")

    # 如果文件不存在，直接写入默认配置
    if not os.path.exists(config_path):
        logger.info(f"配置文件不存在，创建默认配置: {config_path}")
        try:
            os.makedirs(os.path.dirname(config_path), exist_ok=True)
        except Exception:
            pass
        with open(config_path, "w", encoding="utf-8") as f:
            yaml.dump(DEFAULT_CONFIG, f, allow_unicode=True, sort_keys=False, indent=2)
        _config_cache = DEFAULT_CONFIG.copy()
        return _config_cache

    # 文件存在，尝试读取
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            loaded = yaml.safe_load(f)

        # 如果文件为空（loaded is None），视为空字典，并覆盖写入默认配置
        if loaded is None:
            with open(config_path, "w", encoding="utf-8") as fw:
                yaml.dump(DEFAULT_CONFIG, fw, allow_unicode=True, sort_keys=False, indent=2)
            _config_cache = DEFAULT_CONFIG.copy()
            return _config_cache

        # 合并默认配置（防止新增字段缺失）
        merged = DEFAULT_CONFIG.copy()
        def deep_update(base, update):
            for k, v in update.items():
                if isinstance(v, dict) and k in base and isinstance(base[k], dict):
                    deep_update(base[k], v)
                else:
                    base[k] = v
        deep_update(merged, loaded)

        # ===== 调试日志：打印 whitelist 配置 =====
        if "whitelist" in merged:
            logger.info(f"[配置加载调试] whitelist.exact_songs 前5项: {merged['whitelist']['exact_songs'][:5]}")
            for idx, song in enumerate(merged['whitelist']['exact_songs'][:5]):
                logger.info(f"[配置加载调试] exact_songs[{idx}] repr: {repr(song)}")
        # =============================================

        _config_cache = merged
        return _config_cache

    except Exception as e:
        print(f"加载配置文件失败，使用默认配置: {e}")
        # 如果文件损坏，覆盖写回默认配置
        try:
            with open(config_path, "w", encoding="utf-8") as f:
                yaml.dump(DEFAULT_CONFIG, f, allow_unicode=True, sort_keys=False, indent=2)
            print(f"已重新生成默认配置: {config_path}")
        except Exception:
            pass
        _config_cache = DEFAULT_CONFIG.copy()
        return _config_cache


def get_config():
    """获取配置（单例）"""
    return load_config()


def save_config(config_data: dict):
    """
    保存配置到 config.yaml
    config_data: 要保存的配置字典（会与现有配置合并）
    """
    config_path = get_config_path()

    # 读取现有配置
    current = {}
    if os.path.exists(config_path):
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                current = yaml.safe_load(f) or {}
        except Exception:
            current = {}

    # 合并新数据（只更新顶层键，不递归合并）
    for key, value in config_data.items():
        if value is not None:
            current[key] = value

    # 写回文件
    with open(config_path, "w", encoding="utf-8") as f:
        yaml.dump(current, f, allow_unicode=True, sort_keys=False, indent=2)

    # 清除缓存，下次读取时重新加载
    global _config_cache
    _config_cache = None

    logger.info(f"配置已保存到 {config_path}")