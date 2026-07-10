from core.utils.logger_config import get_logger
logger = get_logger(__name__)

def match_songs(playlist_songs: list, music_files: list) -> list:
    """
    歌单歌曲 匹配 音乐文件（仅按歌名匹配，忽略歌手）
    """
    logger.info(f"开始歌单匹配：歌单 {len(playlist_songs)} 首，音乐文件 {len(music_files)} 个")
    match_result = []
    for song in playlist_songs:
        song_name = song["clean_name"]
        matched_files = [f for f in music_files if f["clean_name"] == song_name]
        match_result.append({
            "playlist_song": song,
            "matched_files": matched_files,
            "count": len(matched_files)
        })
    matched_total = sum(1 for item in match_result if item["count"] > 0)
    logger.info(f"匹配完成：共 {len(match_result)} 个歌单条目，匹配成功 {matched_total} 首")
    return match_result