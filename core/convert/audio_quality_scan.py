import os
from mutagen import File as MutagenFile
from core.utils.logger_config import get_logger
logger = get_logger(__name__)

class AudioQualityScanner:
    def __init__(self):
        self.stat_data = {
            "total": 0,
            "standard": 0,
            "high_320": 0,
            "lossless": 0,
            "broken": []
        }

    def scan_single_audio(self, file_path: str):
        if not os.path.exists(file_path):
            return "broken"
        try:
            audio = MutagenFile(file_path)
            if audio is None:
                return "broken"
            ext = os.path.splitext(file_path)[1].lower()
            if ext == ".flac":
                return "lossless"
            bitrate = audio.info.bitrate if hasattr(audio.info, "bitrate") else 0
            if bitrate == 0:
                if hasattr(audio.info, "sample_rate") and hasattr(audio.info, "bits_per_sample"):
                    if audio.info.bits_per_sample >= 16:
                        return "lossless"
                return "standard"
            kbps = bitrate / 1000
            if kbps >= 300:
                return "high_320"
            else:
                return "standard"
        except Exception as e:
            logger.debug(f"检测单文件失败 {file_path}: {e}")
            return "broken"

    def scan_folder(self, scan_dir: str, progress_callback=None):
        self.stat_data = {"total": 0, "standard": 0, "high_320": 0, "lossless": 0, "broken": []}
        audio_suffix = (".mp3", ".flac", ".ogg", ".wav", ".m4a")
        file_list = []
        for root, _, files in os.walk(scan_dir):
            for f in files:
                if f.lower().endswith(audio_suffix):
                    file_list.append(os.path.join(root, f))

        self.stat_data["total"] = len(file_list)
        if self.stat_data["total"] == 0:
            logger.warning(f"音质检测：{scan_dir} 中未找到音频文件")
            return "未扫描到可检测音频文件"

        logger.info(f"开始音质检测，共 {self.stat_data['total']} 个文件")
        for idx, f_path in enumerate(file_list):
            percent = int((idx / self.stat_data["total"]) * 100)
            if progress_callback:
                progress_callback(percent, f"正在检测：{os.path.basename(f_path)}")
            res_type = self.scan_single_audio(f_path)
            if res_type == "lossless":
                self.stat_data["lossless"] += 1
            elif res_type == "high_320":
                self.stat_data["high_320"] += 1
            elif res_type == "standard":
                self.stat_data["standard"] += 1
            else:
                self.stat_data["broken"].append(os.path.basename(f_path))

        report = f"""
===== 音频品质检测报告 =====
本次扫描总歌曲：{self.stat_data['total']} 首
标准音质(<300k)：{self.stat_data['standard']} 首
高品质320K MP3：{self.stat_data['high_320']} 首
无损FLAC/无损格式：{self.stat_data['lossless']} 首
损坏/无法解析文件：{len(self.stat_data['broken'])} 首
"""
        if self.stat_data["broken"]:
            report += "\n损坏文件列表：\n" + "\n".join(f"- {name}" for name in self.stat_data["broken"])
        else:
            report += "\n校验结果：全部文件音频格式正常，无损坏曲目"

        logger.info(f"音质检测完成：总{self.stat_data['total']}，无损{self.stat_data['lossless']}，高品{self.stat_data['high_320']}，标准{self.stat_data['standard']}，损坏{len(self.stat_data['broken'])}")
        return report