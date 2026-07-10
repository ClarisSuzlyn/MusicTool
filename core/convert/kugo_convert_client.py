import os
import sys
import subprocess
import psutil
from core.utils.logger_config import get_logger
logger = get_logger(__name__)

class KugoConvertClient:
    def __init__(self):
        # 判断是否被 PyInstaller 打包
        if getattr(sys, 'frozen', False):
            base_dir = os.path.dirname(sys.executable)
        else:
            # 开发环境：当前文件 core/convert/xxx.py 向上三级到达项目根
            base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

        self.tool_root = os.path.join(base_dir, "tools", "kugo_convert")
        self.hta_path = os.path.join(self.tool_root, "start.hta")
        self.exe_path = os.path.join(self.tool_root, "backend", "bin", "kugo-converter.exe")
        self.ffmpeg_path = os.path.join(self.tool_root, "tools", "ffmpeg.exe")
        self.port = 8080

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
            if proc.info["name"] and proc.info["name"].lower() == "kugo-converter.exe":
                return True
        return False

    def launch_convert_tool(self):
        if not self.check_tool_valid():
            missing = self.get_missing_files()
            msg = "转换工具文件缺失，请检查以下文件是否存在：\n" + "\n".join(f"  - {f}" for f in missing)
            logger.error(msg)
            return False, msg
        if self.is_running():
            logger.info("Kugo转换工具已在运行，打开浏览器")
            subprocess.Popen(["explorer", "http://127.0.0.1:8080"])
            return True, "工具已在运行，已打开浏览器页面"
        logger.info("启动Kugo转换工具...")
        subprocess.Popen(["mshta.exe", self.hta_path], cwd=self.tool_root)
        logger.info("Kugo转换工具启动成功")
        return True, "解密转换工具已启动，浏览器将自动打开 http://127.0.0.1:8080"
