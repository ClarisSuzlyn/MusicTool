"""
正确分类管理模块
功能：从语种文件夹/语种文本/数据表生成正确分类数据，支持预览、导出、设为当前正确分类
"""
import os
import csv
from typing import Dict, List, Tuple, Optional
from core.utils.logger_config import get_logger
from core.utils.file_utils import get_music_files
from core.utils.text_cleaner import clean_text
from core.analysis.correct_loader import load_correct_songs_from_folder

logger = get_logger(__name__)


def generate_from_folder(folder_path: str) -> Dict[str, List[Dict]]:
    """
    从语种文件夹生成正确分类数据
    假设结构：root/中文歌曲/*.mp3, root/日语歌曲/*.mp3, ...
    返回: {"chinese": [...], "japanese": [...], ...}
    """
    result = {
        "chinese": [], "japanese": [], "korean": [],
        "english": [], "instrumental": [], "other": []
    }
    lang_map = {
        "中文": "chinese", "日语": "japanese", "韩语": "korean",
        "英语": "english", "纯音乐": "instrumental", "其他": "other"
    }

    if not os.path.isdir(folder_path):
        logger.warning(f"文件夹不存在：{folder_path}")
        return result

    logger.info(f"从语种文件夹生成正确分类数据：{folder_path}")

    for item in os.listdir(folder_path):
        sub_path = os.path.join(folder_path, item)
        if not os.path.isdir(sub_path):
            continue

        lang_key = None
        for key, lang in lang_map.items():
            if key in item:
                lang_key = lang
                break
        if not lang_key:
            continue

        files = get_music_files(sub_path)
        for f in files:
            name = f.get("name", "")
            singer = f.get("singer", "")
            title = f.get("title", "")
            clean_song = clean_text(title or name)
            clean_singer = clean_text(singer)
            entry = {
                "name": name,
                "clean_name": clean_song,
                "singer": clean_singer,
                "name_song_singer": f"{clean_song}|{clean_singer}" if clean_singer else clean_song,
                "title": title,
                "path": f.get("path", "")
            }
            result[lang_key].append(entry)

    total = sum(len(v) for v in result.values())
    logger.info(f"生成完成：{total} 首")
    return result


def load_from_text_folder(folder_path: str) -> Dict[str, List[Dict]]:
    """从语种文本文件夹加载正确分类数据（复用 correct_loader）"""
    return load_correct_songs_from_folder(folder_path)


def load_from_csv(file_path: str) -> Dict[str, List[Dict]]:
    """
    从CSV数据表加载正确分类数据
    支持中文列名（语种、文件名、歌名等）和英文列名（correct_lang、name等）
    """
    result = {
        "chinese": [], "japanese": [], "korean": [],
        "english": [], "instrumental": [], "other": []
    }
    lang_map = {
        "chinese": "chinese", "japanese": "japanese", "korean": "korean",
        "english": "english", "instrumental": "instrumental", "other": "other"
    }

    if not os.path.exists(file_path):
        logger.warning(f"文件不存在：{file_path}")
        return result

    try:
        # 用 utf-8-sig 自动处理 BOM
        with open(file_path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            fieldnames = reader.fieldnames
            # 去除列名首尾空格（防止不可见字符）
            fieldnames_clean = [fn.strip() for fn in fieldnames]
            logger.info(f"CSV原始列名: {fieldnames_clean}")

            # ===== 第一步：确定语种列（优先级：语种 > correct_lang > language > lang） =====
            lang_col = None
            for target in ["语种", "correct_lang", "language", "lang"]:
                # 在 cleaned fieldnames 中找（忽略大小写）
                for fn in fieldnames_clean:
                    if fn.lower() == target.lower():
                        lang_col = fn
                        break
                if lang_col:
                    break
            # 如果还没找到，尝试模糊匹配（包含"种"或"lang"）
            if lang_col is None:
                for fn in fieldnames_clean:
                    if "种" in fn or "lang" in fn.lower():
                        lang_col = fn
                        break

            if lang_col is None:
                logger.warning("未找到语种列！请确保CSV包含'语种'或'correct_lang'列")
                return result
            logger.info(f"使用语种列: {lang_col}")

            # ===== 第二步：确定其他列 =====
            def find_col(targets, fallback=None):
                for target in targets:
                    for fn in fieldnames_clean:
                        if fn.lower() == target.lower():
                            return fn
                return fallback

            name_col = find_col(["文件名", "name", "file_name"], fallback="name")
            clean_name_col = find_col(["歌名", "clean_name", "song_name"], fallback="name")
            singer_col = find_col(["歌手", "singer", "artist"], fallback="singer")
            name_song_singer_col = find_col(["歌名+歌手", "name_song_singer"], fallback=None)
            title_col = find_col(["标题", "title"], fallback=None)
            path_col = find_col(["路径", "path"], fallback=None)

            logger.info(f"匹配列: 语种={lang_col}, 文件名={name_col}, 歌名={clean_name_col}, 歌手={singer_col}")

            # ===== 第三步：逐行读取 =====
            total_rows = 0
            for row in reader:
                total_rows += 1
                # 获取语种值
                lang_val = row.get(lang_col, "").strip().lower()
                if not lang_val:
                    continue

                # 映射到内部语种键
                if lang_val not in lang_map:
                    logger.warning(f"未知语种：'{lang_val}' (行 {total_rows})")
                    continue
                lang_key = lang_map[lang_val]

                # 获取歌名和歌手（如果取不到，从文件名解析）
                name = row.get(name_col, "").strip() if name_col else ""
                clean_name = row.get(clean_name_col, "").strip() if clean_name_col else ""
                singer = row.get(singer_col, "").strip() if singer_col else ""

                # 如果歌名为空，从文件名提取（去掉扩展名）
                if not clean_name and name:
                    clean_name = clean_text(os.path.splitext(name)[0])
                if not singer and name and " - " in name:
                    # 尝试从文件名提取歌手
                    parts = name.rsplit(" - ", 1)
                    if len(parts) == 2:
                        singer = clean_text(parts[1].strip())
                        # 去掉扩展名
                        if "." in singer:
                            singer = singer.rsplit(".", 1)[0]

                # 构建 name_song_singer
                name_song_singer = row.get(name_song_singer_col, "").strip() if name_song_singer_col else ""
                if not name_song_singer and clean_name and singer:
                    name_song_singer = f"{clean_name}|{singer}"
                elif not name_song_singer and clean_name:
                    name_song_singer = clean_name

                entry = {
                    "name": name,
                    "clean_name": clean_name,
                    "singer": singer,
                    "name_song_singer": name_song_singer,
                    "title": row.get(title_col, "").strip() if title_col else "",
                    "path": row.get(path_col, "").strip() if path_col else ""
                }
                result[lang_key].append(entry)

            total_loaded = sum(len(v) for v in result.values())
            logger.info(f"从CSV加载完成：共 {total_rows} 行，有效加载 {total_loaded} 首")
            if total_loaded == 0:
                logger.warning("未加载到任何歌曲，请检查CSV内容：语种列是否包含 chinese/japanese/english 等值？")

    except Exception as e:
        logger.error(f"导入CSV失败：{e}")
        import traceback
        traceback.print_exc()

    return result


def preview_correct_data(data: Dict[str, List[Dict]]) -> str:
    """生成正确分类数据的预览文本"""
    if not data or not any(data.values()):
        return "无数据"

    lang_names = {
        "chinese": "中文", "japanese": "日语", "korean": "韩语",
        "english": "英语", "instrumental": "纯音乐", "other": "其他"
    }
    total = sum(len(v) for v in data.values())
    preview = f"共 {total} 首\n\n"
    for lang, songs in data.items():
        if songs:
            preview += f"{lang_names.get(lang, lang)}：{len(songs)} 首\n"
            # 显示前5首
            for i, song in enumerate(songs[:5], 1):
                preview += f"  {i}. {song.get('name', '')} （{song.get('clean_name', '')}）\n"
            if len(songs) > 5:
                preview += f"  ... 还有 {len(songs)-5} 首\n"
    return preview


def export_to_text(data: Dict[str, List[Dict]], output_dir: str) -> Tuple[bool, str]:
    """
    将正确分类数据导出为多个文本文件（各语种单独一个）
    返回: (是否成功, 消息)
    """
    lang_names = {
        "chinese": "中文歌曲", "japanese": "日语歌曲", "korean": "韩语歌曲",
        "english": "英语歌曲", "instrumental": "纯音乐", "other": "其他歌曲"
    }
    try:
        os.makedirs(output_dir, exist_ok=True)
        for lang, songs in data.items():
            if not songs:
                continue
            filename = os.path.join(output_dir, f"{lang_names.get(lang, lang)}.txt")
            with open(filename, "w", encoding="utf-8") as f:
                f.write(f"共 {len(songs)} 首\n\n")
                for idx, song in enumerate(songs, 1):
                    name = song.get("name", "")
                    f.write(f"{idx}. {name}\n")
        return True, f"已导出到 {output_dir}"
    except Exception as e:
        logger.error(f"导出文本失败：{e}")
        return False, str(e)


def export_to_csv(data: Dict[str, List[Dict]], output_path: str) -> Tuple[bool, str]:
    """
    将正确分类数据导出为CSV
    返回: (是否成功, 消息)
    """
    try:
        # 先检查文件是否被占用
        if os.path.exists(output_path):
            try:
                with open(output_path, "r", encoding="utf-8") as f:
                    pass
            except PermissionError:
                return False, f"文件被占用：{output_path}\n请关闭该文件后重试"

        all_rows = []
        for lang, songs in data.items():
            for song in songs:
                all_rows.append({
                    "语种": lang,
                    "文件名": song.get("name", ""),
                    "歌名": song.get("clean_name", ""),
                    "歌手": song.get("singer", ""),
                    "歌名+歌手": song.get("name_song_singer", ""),
                    "标题": song.get("title", ""),
                    "路径": song.get("path", "")
                })

        with open(output_path, "w", encoding="utf-8-sig", newline="") as f:
            if all_rows:
                writer = csv.DictWriter(f, fieldnames=all_rows[0].keys())
                writer.writeheader()
                writer.writerows(all_rows)
            else:
                f.write("无数据")

        return True, f"已导出 {len(all_rows)} 条到 {output_path}"
    except PermissionError:
        return False, f"文件被占用：{output_path}\n请关闭该文件后重试"
    except Exception as e:
        logger.error(f"导出CSV失败：{e}")
        return False, str(e)