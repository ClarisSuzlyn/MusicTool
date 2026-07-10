import pandas as pd
import io
from .cleaner import remove_serial_number, clean_song_name, clean_singer

def parse_text(content: str):
    """解析纯文本歌单，格式：歌曲名 - 歌手"""
    songs = []
    lines = content.strip().split("\n")
    for line in lines:
        line = line.strip()
        if not line or "-" not in line:
            continue
        line = remove_serial_number(line)
        if "-" not in line:
            continue
        try:
            name, singer = line.split("-", 1)
            songs.append({
                "raw_name": name.strip(),
                "raw_singer": singer.strip(),
                "clean_name": clean_song_name(name),
                "clean_singer": clean_singer(singer)
            })
        except Exception:
            continue
    return songs

def parse_excel(file_bytes: bytes, filename: str):
    """解析表格文件（xlsx/csv），自动识别歌名和歌手列"""
    try:
        if filename.lower().endswith(".csv"):
            df = pd.read_csv(io.BytesIO(file_bytes))
        else:
            df = pd.read_excel(io.BytesIO(file_bytes))
    except Exception as e:
        return [], f"表格解析失败：{str(e)}"

    columns = [str(c) for c in df.columns]
    name_col, singer_col = None, None

    for col in columns:
        col_low = col.lower()
        if name_col is None and ("歌名" in col or "歌曲" in col or "名称" in col or "title" in col or "name" in col):
            name_col = col
        if singer_col is None and ("歌手" in col or "艺术家" in col or "artist" in col or "singer" in col):
            singer_col = col

    if name_col is None and len(columns) >= 1:
        name_col = columns[0]
    if singer_col is None and len(columns) >= 2:
        singer_col = columns[1]

    songs = []
    for _, row in df.iterrows():
        raw_name = str(row[name_col]) if name_col else ""
        raw_singer = str(row[singer_col]) if singer_col else ""
        if pd.isna(raw_name) or not raw_name.strip():
            continue
        songs.append({
            "raw_name": raw_name.strip(),
            "raw_singer": raw_singer.strip() if raw_singer else "",
            "clean_name": clean_song_name(raw_name),
            "clean_singer": clean_singer(raw_singer)
        })
    return songs, None