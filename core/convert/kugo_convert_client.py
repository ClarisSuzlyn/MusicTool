import os
import sys
import subprocess
import psutil
from core.utils.logger_config import get_logger
from core.utils.path_utils import get_resource_path
from core.utils.path_utils import normalize_path

logger = get_logger(__name__)


class KugoConvertClient:
    def __init__(self):
        # ---- 使用统一的 get_resource_path ----
        self.tool_root = get_resource_path("tools/kugo_convert")
        self.hta_path = os.path.join(self.tool_root, "start.hta")
        self.exe_path = os.path.join(self.tool_root, "backend", "bin", "kugo-converter.exe")
        self.ffmpeg_path = os.path.join(self.tool_root, "tools", "ffmpeg.exe")
        self.port = 8080


        logger.info(f"Kugo转换工具根目录: {normalize_path(self.tool_root)}")
        logger.info(f"HTA文件路径: {normalize_path(self.hta_path)}")
        logger.info(f"EXE文件路径: {normalize_path(self.exe_path)}")

    def get_missing_files(self) -> list:
        missing = []
        for f in [self.hta_path, self.exe_path, self.ffmpeg_path]:
            if not os.path.exists(f):
                missing.append(f)
        return missing

    def check_tool_valid(self) -> bool:
        return len(self.get_missing_files()) == 0

    def is_running(self) -> bool:
        for proc in psutil.process_iter(["name"]):
            try:
                if proc.info["name"] and proc.info["name"].lower() == "kugo-converter.exe":
                    return True
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return False

    def launch_convert_tool(self):
        if not self.check_tool_valid():
            missing = self.get_missing_files()
            msg = "转换工具文件缺失，请检查以下文件是否存在：\n" + "\n".join(f"  - {f}" for f in missing)
            logger.error(msg)
            return False, msg

        if self.is_running():
            logger.info("Kugo转换工具已在运行，打开浏览器")
            subprocess.Popen(["explorer", f"http://127.0.0.1:{self.port}"])
            return True, "工具已在运行，已打开浏览器页面"

        logger.info("启动Kugo转换工具...")
        logger.info(f"执行命令: mshta.exe {self.hta_path}")
        logger.info(f"工作目录: {self.tool_root}")

        if not os.path.exists(self.hta_path):
            logger.error(f"HTA文件不存在: {self.hta_path}")
            return False, f"HTA文件不存在: {self.hta_path}"

        try:
            subprocess.Popen(
                ["mshta.exe", self.hta_path],
                cwd=self.tool_root,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            )
            logger.info("Kugo转换工具启动成功")
            return True, f"解密转换工具已启动，浏览器将自动打开 http://127.0.0.1:{self.port}"
        except Exception as e:
            logger.error(f"启动Kugo转换工具失败: {e}")
            return False, f"启动失败: {str(e)}"