import re

# 常见音频扩展名（不区分大小写）
AUDIO_EXTENSIONS = {'.mp3', '.flac', '.wav', '.m4a', '.ogg', '.ape', '.aac', '.wma'}

def remove_audio_ext(text: str) -> str:
    """去除字符串末尾的音频扩展名（忽略大小写）"""
    if not text:
        return text
    text = text.strip()
    lower = text.lower()
    for ext in AUDIO_EXTENSIONS:
        if lower.endswith(ext):
            return text[:-len(ext)]
    return text

def clean_text(text):
    """通用文本清洗：全角转半角、合并空格"""
    text = str(text).strip()
    text = text.replace("　", " ")
    text = re.sub(r"\s+", " ", text)
    return text.strip()

def remove_serial_number(line):
    line = line.strip()
    line = re.sub(r"^[\(（]?\d+[\.、\)）]\s*", "", line)
    return line.strip()

def clean_song_name(name):
    """清洗歌名：去除括号、标准化、转小写，并去除末尾扩展名"""
    name = clean_text(name)
    name = re.sub(r"[\(（\[【].*?[\)）\]】]", "", name)
    name = clean_text(name)
    name = remove_audio_ext(name)
    return name.lower()

def clean_singer(singer):
    """清洗歌手：分割多歌手，转小写，并去除每个歌手的扩展名"""
    singer = clean_text(singer)
    singer_list = re.split(r"[、/,&\s]+", singer)
    return {remove_audio_ext(s.strip().lower()) for s in singer_list if s.strip()}