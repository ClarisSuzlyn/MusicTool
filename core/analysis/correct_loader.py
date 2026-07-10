import os
import re
from typing import Dict, List
from core.utils.logger_config import get_logger

logger = get_logger(__name__)

from core.utils.text_cleaner import clean_text

def load_correct_songs_from_folder(folder_path: str) -> Dict[str, List[dict]]:
    """
    从分类文本文件夹加载正确分类
    返回: {
        "chinese": [...], "japanese": [...], ...
    }
    每个歌曲条目包含：
        - name: 完整文件名（去掉序号后保留原样，用于第一级匹配）
        - clean_name: 歌名（用于第三级匹配）
        - singer: 歌手名（去除扩展名，用于第二级匹配）
        - name_song_singer: 歌名|歌手（用于第二级匹配）
    """
    result = {
        "chinese": [], "japanese": [], "korean": [],
        "english": [], "instrumental": [], "other": [], "unknown": []
    }

    # 文件名 → 语种映射
    lang_map = {
        "中文": "chinese", "日语": "japanese", "韩语": "korean",
        "英语": "english", "纯音乐": "instrumental", "其他": "other"
    }

    if not os.path.isdir(folder_path):
        logger.warning(f"文件夹不存在：{folder_path}")
        return result

    logger.info(f"开始加载正确分类文本，文件夹：{folder_path}")

    for filename in os.listdir(folder_path):
        if not filename.endswith(".txt"):
            continue

        # 识别语种
        lang_key = None
        for key, lang in lang_map.items():
            if key in filename:
                lang_key = lang
                break
        if not lang_key:
            logger.info(f"  跳过文件（文件名不包含关键词）：{filename}")
            continue

        file_path = os.path.join(folder_path, filename)
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()
        except Exception as e:
            logger.error(f"  读取文件失败：{filename}，错误：{e}")
            continue

        lines = content.strip().split("\n")
        count = 0
        for line in lines:
            line = line.strip()
            if not line:
                continue
            # 跳过统计行（如"共 167 首"）和注释行（如"注："）
            if line.startswith("共") or line.startswith("注："):
                continue

            # 去除序号（如 "1. " 或 "1、" 或 "1）"）
            match = re.match(r'^\d+[\.、）\)]\s*(.+)$', line)
            if match:
                line = match.group(1).strip()
            else:
                # 也匹配没有空格的序号，如 "1.Cinderella"
                match = re.match(r'^\d+[\.、）\)](.+)$', line)
                if match:
                    line = match.group(1).strip()

            if not line:
                continue

            # ============================================================
            # 第一级：完整文件名（去掉序号后保留原样）
            # ============================================================
            full_name = line  # 例如 "Cinderella-灰姑娘 (填词作品翻唱) - 泠鸢yousa.mp3"

            # ============================================================
            # 第二级：歌名 + 歌手
            # ============================================================
            song_name = full_name
            singer = ""
            if " - " in full_name:
                parts = full_name.rsplit(" - ", 1)
                song_name = parts[0].strip()
                singer = parts[1].strip()
                # 去除歌手中的扩展名（如 .mp3、.flac）
                if "." in singer:
                    singer = singer.rsplit(".", 1)[0]
            # 如果按 " - " 分割失败，尝试按空格或制表符分割（兜底）
            elif "\t" in full_name:
                parts = full_name.rsplit("\t", 1)
                song_name = parts[0].strip()
                singer = parts[1].strip() if len(parts) > 1 else ""

            # 如果还是解析不到歌手，singer 保留为空
            name_song_singer = f"{song_name}|{singer}" if singer else song_name

            # ============================================================
            # 第三级：歌名（song_name 本身）
            # ============================================================

            if not song_name:
                continue

            # ============================================================
            # 构建条目（所有键统一转小写，解决大小写不一致问题）
            # ============================================================
            # ============================================================
            # 构建条目（使用统一清洗规则）
            # ============================================================
            clean_song = clean_text(song_name)
            clean_singer = clean_text(singer)
            clean_name_song_singer = f"{clean_song}|{clean_singer}" if clean_singer else clean_song

            entry = {
                "name": full_name,                              # 完整文件名（原样）
                "name_lower": full_name.lower(),                # 完整文件名（小写）
                "clean_name": clean_song,                       # 歌名（清洗后）
                "clean_name_lower": clean_song.lower(),         # 歌名（清洗后+小写）
                "singer": clean_singer,                         # 歌手（清洗后）
                "singer_lower": clean_singer.lower(),           # 歌手（清洗后+小写）
                "name_song_singer": clean_name_song_singer,     # 歌名|歌手（清洗后）
                "name_song_singer_lower": clean_name_song_singer.lower(),  # 歌名|歌手（清洗后+小写）
                "path": "",
                "title": song_name,
                "raw_name": song_name,
                "raw_singer": singer,
            }
            result[lang_key].append(entry)
            count += 1

        logger.info(f"  ✅ {filename} → {lang_key}，加载 {count} 首")

    # 打印汇总
    total = sum(len(v) for v in result.values())
    logger.info("=" * 50)
    logger.info("【正确分类文本加载完成】汇总：")
    for lang, songs in result.items():
        if songs:
            logger.info(f"  {lang}: {len(songs)} 首")
    logger.info(f"  合计: {total} 首")
    logger.info("=" * 50)

    return result