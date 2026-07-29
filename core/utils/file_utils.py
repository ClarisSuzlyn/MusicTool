import os
import shutil
from typing import List
from pathlib import Path
from core.utils.path_utils import normalize_path

from core.utils.logger_config import get_logger
logger = get_logger(__name__)

# 顶部统一导入，避免函数内导入报错
from core.utils.cleaner import clean_song_name, remove_serial_number

def get_audio_info(file_path: str) -> dict:
    """读取音频元数据，极端容错"""
    try:
        from mutagen import File as MutagenFile
        audio = MutagenFile(file_path, easy=True)
        if audio is None:
            raise Exception("不支持的格式")
        title = audio.get('title', [os.path.splitext(os.path.basename(file_path))[0]])[0]
        singer = audio.get('artist', [''])[0]
        # ===== 新增：如果歌手为空或只有空格，从文件名中提取 =====
        if not singer or singer.strip() == "" or singer == "未知歌手":
            name = os.path.basename(file_path)
            name_no_ext = os.path.splitext(name)[0]
            if " - " in name_no_ext:
                # 尝试提取 " - " 后面的部分作为歌手
                singer = name_no_ext.rsplit(" - ", 1)[1].strip()
            else:
                singer = "未知歌手"
        # =========================================================
        return {"title": str(title), "singer": str(singer)}
    except Exception as e:
        name = os.path.splitext(os.path.basename(file_path))[0]
        # ===== 新增：异常时也尝试从文件名提取歌手 =====
        singer = "未知歌手"
        if " - " in name:
            parts = name.rsplit(" - ", 1)
            if len(parts) == 2:
                singer = parts[1].strip()
        # ================================================
        return {"title": name, "singer": singer}

def _parse_filename_to_song(filename: str) -> str:
    """和歌单完全一致的歌名清洗规则"""
    name_no_ext = os.path.splitext(filename)[0]
    name_no_serial = remove_serial_number(name_no_ext)
    if "-" in name_no_serial:
        song_name = name_no_serial.split("-", 1)[0].strip()
    else:
        song_name = name_no_serial.strip()
    return clean_song_name(song_name)

def get_music_files(folder_path: str) -> list:
    """遍历文件夹，带详细错误打印"""
    music_ext = {".mp3", ".flac", ".wav", ".ape", ".ogg", ".m4a"}
    files = []
    error_count = 0

    if not os.path.isdir(folder_path):
        logger.error(f"文件夹不存在：{folder_path}")
        return []
    for root, _, filenames in os.walk(folder_path):
        for filename in filenames:
            ext = os.path.splitext(filename)[1].lower()
            if ext not in music_ext:
                continue
            try:
                path = os.path.join(root, filename)
                audio_info = get_audio_info(path)
                clean_name = _parse_filename_to_song(filename)
                files.append({
                    "name": filename,
                    "path": normalize_path(path),
                    "clean_name": clean_name,
                    "title": audio_info["title"],
                    "singer": audio_info["singer"]
                })
            except Exception as e:
                error_count += 1
                logger.error(f"解析失败：{filename}，原因：{e}")
                continue

    logger.info(f"文件扫描完成，成功 {len(files)} 首，失败 {error_count} 首")
    return files

def copy_files(file_paths: List[str], target_folder: str) -> int:
    """复制文件到目标文件夹"""
    os.makedirs(target_folder, exist_ok=True)
    count = 0
    for path in file_paths:
        try:
            if os.path.exists(path):
                filename = os.path.basename(path)
                shutil.copy2(path, os.path.join(target_folder, filename))
                count += 1
        except:
            continue
    return count

def create_split_folder(base_dir: str, split_index: int = 0) -> str:
    """
    创建分片分类文件夹
    split_index=0 → music_sort_out
    split_index>=1 → music_sort_out_1 / music_sort_out_2
    """
    base_name = "music_sort_out"
    if split_index > 0:
        folder_name = f"{base_name}_{split_index}"
    else:
        folder_name = base_name
    full_path = os.path.join(base_dir, folder_name)
    encrypt_dir = os.path.join(full_path, "encrypt_kugou")
    normal_dir = os.path.join(full_path, "normal_audio")
    Path(encrypt_dir).mkdir(parents=True, exist_ok=True)
    Path(normal_dir).mkdir(parents=True, exist_ok=True)
    return full_path

def copy_audio_to_split(source_file_list: list, target_dir: str, is_encrypt: bool):
    """复制音频文件到对应分片子文件夹，不移动原文件"""
    sub_folder = "encrypt_kugou" if is_encrypt else "normal_audio"
    target_sub = os.path.join(target_dir, sub_folder)
    for file_path in source_file_list:
        try:
            shutil.copy2(file_path, target_sub)
        except Exception as e:
            logger.error(f"复制失败 {file_path}: {e}")

def clean_all_sort_temp(root_dir: str):
    """一键清理所有music_sort_out分片临时文件夹"""
    scan_dirs = []
    for entry in os.listdir(root_dir):
        full_p = os.path.join(root_dir, entry)
        if os.path.isdir(full_p):
            if entry == "music_sort_out" or entry.startswith("music_sort_out_"):
                scan_dirs.append(full_p)
    for d in scan_dirs:
        try:
            shutil.rmtree(d)
        except Exception as e:
            logger.error(f"清理文件夹失败 {d}: {e}")
    return len(scan_dirs)