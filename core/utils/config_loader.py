import logging
import os
import sys
import yaml
from core.utils.logger_config import get_logger
logger = get_logger(__name__)

# 默认配置（所有策略参数均已包含）
DEFAULT_CONFIG = {
    "kugou_exe_path": "",
    "split_file_limit": 300,
    "last_source_music_dir": "",
    "last_decode_output_dir": "",
    "general_trans_output_dir": "./convert_output",

    "classify": {
        "model": "small",
        "device": "auto"
    },

    "language": {
        "main_langs": ["zh", "ja", "ko", "en"],
        "blacklist_langs": ["km", "sn", "jw", "si", "br", "nn"],
        "other_langs": ["vi", "fr", "la", "es", "ru"]
    },

    "whitelist": {
        "mode": "exact_first",  # exact_first / exact_only / fuzzy_only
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
        "fuzzy_keywords": [
            "国歌", "义勇军", "解放军", "军歌", "强军",
            "武警", "志愿军", "八路军", "新四军", "红军",
            "长征", "抗战", "抗美援朝", "少先队", "共青团",
            "团歌", "队歌", "红歌", "祖国", "建党",
            "人民军队", "古田", "三大纪律"
        ]
    },

    "instrumental_keywords": [
        "(BGM)", "[BGM]", "（BGM）",
        "(伴奏)", "[伴奏]", "（伴奏）",
        "(Instrumental)", "[Instrumental]", "（Instrumental）"
    ],

    "thresholds": {
        "high_conf_ratio_threshold": 0.3,
        "high_conf_ratio_exemption": 0.25,
        "best_conf_exemption": 0.7,
        "active_ratio_exemption": 0.95,
        "penalty_blacklist": 0.4,
        "main_lang_ratio_threshold": 0.6,
        "low_conf_activity_threshold": 0.6,
        "high_activity_threshold": 0.98,
        "instrumental_threshold": 0.6,
        "low_confidence_threshold": 0.3,
        "other_lang_min_conf": 0.6,
        "other_lang_min_high_conf_ratio": 0.6,
        "transcribe_threshold": 0.7,
        "text_len_threshold": 3,
        # ===== 新增：兜底逻辑参数 =====
        "fallback_min_high_conf_ratio": 0.3,
        "fallback_max_best_conf": 0.5,
    },

    "window": {
        "window_duration": 30.0,
        "max_windows": 5,
        "enhanced_max_windows": 8,
        "enhanced_instrumental_threshold": 0.55,
        "short_song_duration": 60,
        "short_song_windows": 3,
        "short_song_threshold": 0.2,
        "ultra_short_duration": 20
    },

    "energy_threshold": 0.005,
    "active_ratio_threshold": 0.20,
    "active_window_ratio_threshold": 0.30
}

_config_cache = None

def get_config_path():
    """获取 config.yaml 的路径（项目根目录）"""
    if getattr(sys, 'frozen', False):
        base_dir = os.path.dirname(sys.executable)
    else:
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base_dir, "config.yaml")

def load_config():
    """加载配置，若不存在或为空则创建默认配置"""
    global _config_cache
    if _config_cache is not None:
        return _config_cache

    config_path = get_config_path()

    # 如果文件不存在，直接写入默认配置
    if not os.path.exists(config_path):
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

        # ===== 新增调试日志：打印 whitelist 配置 =====
        if "whitelist" in merged:
            logger = logging.getLogger('MusicTool')  # 或使用 print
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