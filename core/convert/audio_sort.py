import os
from core.utils.file_utils import create_split_folder, copy_audio_to_split
from core.utils.logger_config import get_logger
logger = get_logger(__name__)

class AudioSorter:
    def __init__(self, source_root: str, split_limit: int = 300, copy_ordinary: bool = True):
        self.source_root = os.path.abspath(source_root)
        self.split_limit = split_limit
        self.copy_ordinary = copy_ordinary
        self.encrypt_suffix = (".kgg", ".kgm", ".kgma")
        self.normal_suffix = (".mp3", ".flac")
        self.all_encrypt_files = []
        self.all_normal_files = []
        self.split_folder_list = []
        self.total_count = 0
        # 临时目录前缀，扫描时排除
        self.temp_dir_prefix = "music_sort_out"

    def scan_all_audio(self):
        """递归扫描源文件夹，排除自身生成的临时目录"""
        for root, dirs, files in os.walk(self.source_root):
            # 关键：过滤掉临时分类文件夹，避免重复扫描
            dirs[:] = [d for d in dirs if not d.startswith(self.temp_dir_prefix)]

            for f in files:
                lower_name = f.lower()
                full_path = os.path.join(root, f)
                if lower_name.endswith(self.encrypt_suffix):
                    self.all_encrypt_files.append(full_path)
                elif lower_name.endswith(self.normal_suffix):
                    self.all_normal_files.append(full_path)
        self.total_count = len(self.all_encrypt_files) + len(self.all_normal_files)

    def split_and_copy(self, progress_callback=None):

        logger.info(
            f"开始音频分类，源文件夹：{self.source_root}，单文件夹上限：{self.split_limit}，分离普通音频：{self.copy_ordinary}")
        """分片复制文件，回调同步UI进度"""
        self.scan_all_audio()
        if self.total_count == 0:
            logger.warning("未扫描到任何音频文件")
            return [], "未扫描到任何音频文件"

        # 进度0% 扫描完成
        if progress_callback:
            progress_callback(0, f"扫描完成，共发现 {self.total_count} 个音频文件")

        encrypt_total = len(self.all_encrypt_files)
        normal_total = len(self.all_normal_files)
        all_file_group = []

        # 拆分加密文件
        for i in range(0, encrypt_total, self.split_limit):
            chunk = self.all_encrypt_files[i:i + self.split_limit]
            all_file_group.append({"encrypt": chunk, "normal": []})

        # 普通音频拆分
        if self.copy_ordinary:
            normal_chunks = []
            for i in range(0, normal_total, self.split_limit):
                normal_chunks.append(self.all_normal_files[i:i + self.split_limit])
            # 补齐分片数量
            max_len = max(len(all_file_group), len(normal_chunks))
            while len(all_file_group) < max_len:
                all_file_group.append({"encrypt": [], "normal": []})
            for idx, normal_chunk in enumerate(normal_chunks):
                all_file_group[idx]["normal"] = normal_chunk

        # 进度50% 开始复制
        if progress_callback:
            progress_callback(50, f"共{len(all_file_group)}个分片，正在复制文件")

        # 循环创建分片并复制
        for idx, group in enumerate(all_file_group):
            split_path = create_split_folder(self.source_root, split_index=idx if idx > 0 else 0)
            self.split_folder_list.append(split_path)
            # 复制加密文件
            if len(group["encrypt"]) > 0:
                copy_audio_to_split(group["encrypt"], split_path, is_encrypt=True)
            # 复制普通音频
            if self.copy_ordinary and len(group["normal"]) > 0:
                copy_audio_to_split(group["normal"], split_path, is_encrypt=False)

        # 进度100% 完成
        if progress_callback:
            progress_callback(100, "文件分片分类复制完成")

        # 构造结果消息
        msg = f"生成分片文件夹{len(self.split_folder_list)}个，加密文件{encrypt_total}首，普通音频{normal_total}首"
        logger.info(msg)

        return self.split_folder_list, msg
