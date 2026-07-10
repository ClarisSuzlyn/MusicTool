from .name_classifier import classify_audio_by_name, NameClassifyResult, classify_audio
from .audio_classifier import AudioClassifier
from .classify_pipeline import ClassifyPipeline, ClassifyMode

__all__ = [
    "classify_audio",  # 兼容旧接口，必须保留
    "classify_audio_by_name", "NameClassifyResult",
    "AudioClassifier",
    "ClassifyPipeline", "ClassifyMode"
]