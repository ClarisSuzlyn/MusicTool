def export_songs_to_txt(song_list, file_path, add_number=True):
    """
    将歌曲列表导出为TXT文件
    :param song_list: 歌曲列表，每项包含 raw_name 和 raw_singer
    :param file_path: 导出文件路径
    :param add_number: 是否添加行首序号
    """
    lines = []
    for idx, song in enumerate(song_list, 1):
        line = f"{idx}. {song['raw_name']} - {song['raw_singer']}" if add_number else f"{song['raw_name']} - {song['raw_singer']}"
        lines.append(line)

    with open(file_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return len(lines)