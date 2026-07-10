from .utils import *
# 比对匹配
from .compare import compare_songs, match_songs
# 歌曲分类（兼容原有接口+新接口）
from .classify import (
    classify_audio,  # 兼容旧接口
    classify_audio_by_name, NameClassifyResult,
    AudioClassifier, ClassifyPipeline, ClassifyMode
)
# 格式转换
from .convert import (
    AudioSorter, KuGouPlayerHelper, KugoConvertClient,
    AudioQualityScanner, GeneralTranscoder
)

__all__ = [
    # utils
    "clean_text", "remove_serial_number", "clean_song_name", "clean_singer",
    "get_audio_info", "get_music_files", "copy_files",
    "create_split_folder", "copy_audio_to_split", "clean_all_sort_temp",
    "parse_text", "parse_excel", "export_songs_to_txt",
    # compare
    "compare_songs", "match_songs",
    # classify
    "classify_audio", "classify_audio_by_name", "NameClassifyResult",
    "AudioClassifier", "ClassifyPipeline", "ClassifyMode",
    # convert
    "AudioSorter", "KuGouPlayerHelper", "KugoConvertClient",
    "AudioQualityScanner", "GeneralTranscoder"
]