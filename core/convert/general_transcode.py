import os
import sys
import subprocess
from pathlib import Path
from core.utils.logger_config import get_logger
logger = get_logger(__name__)

class GeneralTranscoder:
    def __init__(self):
        # 判断是否被 PyInstaller 打包
        if getattr(sys, 'frozen', False):
            base_dir = os.path.dirname(sys.executable)
        else:
            # 开发环境：当前文件 core/convert/xxx.py 向上三级到达项目根
            base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

        ffmpeg_root = os.path.join(base_dir, "tools", "kugo_convert", "tools")
        self.ffmpeg_bin = os.path.join(ffmpeg_root, "ffmpeg.exe")
        self.bitrate_map = {
            "128k": "-b:a 128k",
            "192k": "-b:a 192k",
            "256k": "-b:a 256k",
            "320k": "-b:a 320k"
        }

    def transcode_file(self, source_path: str, out_dir: str, target_format: str, bitrate: str):
        base_name = os.path.splitext(os.path.basename(source_path))[0]
        out_path = os.path.join(out_dir, f"{base_name}.{target_format.lower()}")
        cmd = [self.ffmpeg_bin, "-y", "-i", source_path]
        if target_format == "flac":
            cmd.extend(["-c:a", "flac"])
        else:
            cmd.extend(["-c:a", "libmp3lame"])
            cmd.extend(self.bitrate_map[bitrate].split())
        cmd.append(out_path)
        try:
            subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300)
            return True, f"转换成功：{os.path.basename(out_path)}"
        except Exception as e:
            logger.error(f"转换失败 {source_path} -> {target_format}，命令：{' '.join(cmd)}，错误：{e}", exc_info=True)
            return False, f"转换失败 {os.path.basename(source_path)}：{str(e)}"

    def batch_transcode(self, source_dir: str, out_dir: str, target_fmt: str, bitrate: str, progress_callback=None,
                        check_cancel=None):
        """
        批量转换音频文件
        :param source_dir: 源文件夹路径
        :param out_dir: 输出文件夹路径
        :param target_fmt: 目标格式（mp3/flac/wav）
        :param bitrate: 码率（128k/192k/256k/320k/无损）
        :param progress_callback: 进度回调函数，接收 (percent, msg)
        :param check_cancel: 取消检查函数，返回 True 表示用户取消
        :return: 转换结果日志字符串
        """
        Path(out_dir).mkdir(parents=True, exist_ok=True)
        support_suffix = (".mp3", ".flac", ".ogg", ".wav", ".m4a")
        file_list = []
        for root, _, files in os.walk(source_dir):
            for f in files:
                if f.lower().endswith(support_suffix):
                    file_list.append(os.path.join(root, f))
        total = len(file_list)
        success_count = 0
        fail_msg_list = []
        if total == 0:
            return "未找到可转换音频文件"

        for idx, f_path in enumerate(file_list):
            # ---- 检查用户是否取消 ----
            if check_cancel and check_cancel():
                break

            percent = int((idx / total) * 100)
            if progress_callback:
                progress_callback(percent, f"正在转换：{os.path.basename(f_path)}")

            ok, msg = self.transcode_file(f_path, out_dir, target_fmt, bitrate)
            if ok:
                success_count += 1
            else:
                fail_msg_list.append(msg)

        # ---- 判断是否被取消 ----
        if check_cancel and check_cancel():
            return f"转换已取消，已处理 {idx} 首"

        log_text = f"批量转换完成，总计{total}首，成功{success_count}首，失败{len(fail_msg_list)}首\n"
        if len(fail_msg_list) > 0:
            log_text += "失败列表：\n" + "\n".join(fail_msg_list)
        return log_text