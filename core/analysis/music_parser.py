import os
from typing import List, Dict
from core.utils.logger_config import get_logger
from core.utils.text_cleaner import clean_text

logger = get_logger(__name__)


def parse_music_folder(folder_path: str) -> List[Dict[str, str]]:
    """
    解析音乐文件夹，提取每首歌的三列信息
    返回: [
        {
            "name": "完整文件名",
            "name_song_singer": "歌名|歌手（清洗后）",
            "song_name": "歌名（清洗后）",
            "singer": "歌手（清洗后）"
        },
        ...
    ]
    """
    from core.utils.file_utils import get_music_files
    from core.classify.name_classifier import classify_audio_by_name

    result = []
    if not os.path.isdir(folder_path):
        logger.warning(f"文件夹不存在：{folder_path}")
        return result

    logger.info(f"开始解析音乐文件夹：{folder_path}")

    # 获取所有音乐文件
    files = get_music_files(folder_path)
    total = len(files)
    logger.info(f"扫描到 {total} 首歌曲")

    for idx, f_info in enumerate(files, 1):
        # 原始信息
        raw_name = f_info.get("name", "")
        raw_singer = f_info.get("singer", "")
        raw_title = f_info.get("title", "")

        # 使用统一清洗规则
        clean_song = clean_text(raw_title or raw_name)
        clean_singer = clean_text(raw_singer)

        # 构建歌名|歌手
        name_song_singer = f"{clean_song}|{clean_singer}" if clean_singer else clean_song

        result.append({
            "name": raw_name,                    # 完整文件名
            "name_song_singer": name_song_singer,  # 歌名|歌手（清洗后）
            "song_name": clean_song,             # 歌名（清洗后）
            "singer": clean_singer,              # 歌手（清洗后）
        })

    logger.info(f"解析完成，共 {len(result)} 首")
    return result
