import os
import re
from typing import List, Dict
from core.utils.logger_config import get_logger
from core.utils.text_cleaner import clean_text

logger = get_logger(__name__)


def parse_text_folder(folder_path: str) -> List[Dict[str, str]]:
    """
    解析分类文本文件夹，提取每首歌的三列信息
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
    result = []
    if not os.path.isdir(folder_path):
        logger.warning(f"文件夹不存在：{folder_path}")
        return result

    logger.info(f"开始解析分类文本文件夹：{folder_path}")

    for filename in os.listdir(folder_path):
        if not filename.endswith(".txt"):
            continue

        file_path = os.path.join(folder_path, filename)
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()
        except Exception as e:
            logger.error(f"读取文件失败：{filename}，错误：{e}")
            continue

        lines = content.strip().split("\n")
        for line in lines:
            line = line.strip()
            if not line:
                continue
            if line.startswith("共") or line.startswith("注："):
                continue

            # 去除序号
            match = re.match(r'^\d+[\.、）\)]\s*(.+)$', line)
            if match:
                line = match.group(1).strip()
            else:
                match = re.match(r'^\d+[\.、）\)](.+)$', line)
                if match:
                    line = match.group(1).strip()

            if not line:
                continue

            # 解析歌名和歌手
            full_name = line
            song_name = full_name
            singer = ""

            if " - " in full_name:
                parts = full_name.rsplit(" - ", 1)
                song_name = parts[0].strip()
                singer = parts[1].strip()
                # 去除歌手中的扩展名
                if "." in singer:
                    singer = singer.rsplit(".", 1)[0]

            # 使用统一清洗规则
            clean_song = clean_text(song_name)
            clean_singer = clean_text(singer)

            result.append({
                "name": full_name,
                "name_song_singer": f"{clean_song}|{clean_singer}" if clean_singer else clean_song,
                "song_name": clean_song,
                "singer": clean_singer,
            })

    logger.info(f"解析完成，共 {len(result)} 首")
    return result
