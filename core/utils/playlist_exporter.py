from typing import List
from core.utils.file_utils import get_music_files
from core.utils.text_cleaner import clean_text
from core.utils.logger_config import get_logger

logger = get_logger(__name__)


def generate_playlist_content(folder_path: str, format_text: str, with_extension: bool) -> List[str]:
    """
    从音乐文件夹生成歌单内容
    format_text: "完整文件名" / "歌名 - 歌手" / "歌手 - 歌名"
    with_extension: 是否带文件扩展名
    """
    files = get_music_files(folder_path)
    if not files:
        logger.warning(f"文件夹中未扫描到音乐文件：{folder_path}")
        return []

    result = []
    for f_info in files:
        name = f_info.get("name", "")
        title = f_info.get("title", "") or name
        singer = f_info.get("singer", "")

        # 清洗
        clean_title = clean_text(title)
        clean_singer = clean_text(singer)

        # 根据格式生成行
        if format_text == "完整文件名":
            line = name
            # 如果带扩展名，name已经包含扩展名，不需要额外添加
            # 但实际业务中需要决定是否添加扩展名
            if not with_extension and name:
                # 去掉扩展名
                line = name.rsplit(".", 1)[0]
        elif format_text == "歌名 - 歌手":
            if clean_title and clean_singer:
                line = f"{clean_title} - {clean_singer}"
            elif clean_title:
                line = clean_title
            else:
                line = name
            # 添加扩展名
            if with_extension and name:
                ext = name.rsplit(".", 1)[-1] if "." in name else "mp3"
                if not line.endswith(f".{ext}"):
                    line = f"{line}.{ext}"
        elif format_text == "歌手 - 歌名":
            if clean_singer and clean_title:
                line = f"{clean_singer} - {clean_title}"
            elif clean_title:
                line = clean_title
            else:
                line = name
            # 添加扩展名
            if with_extension and name:
                ext = name.rsplit(".", 1)[-1] if "." in name else "mp3"
                if not line.endswith(f".{ext}"):
                    line = f"{line}.{ext}"
        else:
            line = name

        result.append(line)

    logger.info(f"生成歌单完成：{len(result)} 首")
    return result


def export_playlist(content: List[str], output_path: str):
    """导出歌单到文件"""
    with open(output_path, "w", encoding="utf-8") as f:
        for line in content:
            f.write(line + "\n")