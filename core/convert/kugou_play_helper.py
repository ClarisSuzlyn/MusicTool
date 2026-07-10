import os
import time
import subprocess
import psutil
import ctypes
from ctypes import wintypes
from core.utils.logger_config import get_logger
logger = get_logger(__name__)

class KuGouPlayerHelper:
    def __init__(self):
        self.kugou_exe = ""
        self.play_sleep_sec = 6
        self.reg_paths = [
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\KuGou",
            r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\KuGou"
        ]
        self.common_drives = ["C:", "D:", "E:", "F:"]

    def _find_kugou_in_dir(self, root_dir: str) -> str:
        """在目录下查找 KuGou.exe，优先根目录，再递归子目录"""
        if not os.path.isdir(root_dir):
            return ""
        root_exe = os.path.join(root_dir, "KuGou.exe")
        if os.path.exists(root_exe):
            return os.path.normpath(root_exe)
        for root, dirs, files in os.walk(root_dir):
            if "KuGou.exe" in files:
                return os.path.normpath(os.path.join(root, "KuGou.exe"))
        return ""

    def auto_scan_kugou_exe(self) -> str:
        logger.info("开始自动检索酷狗安装路径...")
        exe_path = ""  # 提前初始化
        # 1. 注册表
        try:
            advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
            HKEY_LOCAL_MACHINE = wintypes.HKEY(0x80000002)
            KEY_READ = 0x20019
            for reg_path in self.reg_paths:
                hkey = wintypes.HKEY()
                res = advapi32.RegOpenKeyExW(HKEY_LOCAL_MACHINE, reg_path, 0, KEY_READ, ctypes.byref(hkey))
                if res == 0:
                    buf = ctypes.create_unicode_buffer(1024)
                    buf_len = wintypes.DWORD(1024)
                    val_res = advapi32.RegQueryValueExW(hkey, "InstallLocation", None, None, ctypes.byref(buf), ctypes.byref(buf_len))
                    if val_res == 0 and buf.value:
                        install_path = buf.value.strip()
                        exe_path = self._find_kugou_in_dir(install_path)
                        if exe_path:
                            self.kugou_exe = exe_path
                            advapi32.RegCloseKey(hkey)
                            return exe_path
                    advapi32.RegCloseKey(hkey)
        except Exception:
            pass

        # 2. 常见盘符遍历
        for drive in self.common_drives:
            # 标准安装路径
            for base in ["Program Files", "Program Files (x86)", ""]:
                if base:
                    test_dir = os.path.join(drive, base, "KGMusic")
                else:
                    test_dir = os.path.join(drive, "KGMusic")
                exe = self._find_kugou_in_dir(test_dir)
                if exe:
                    self.kugou_exe = exe
                    return exe

            # 遍历盘符下自定义目录
            try:
                for entry in os.listdir(drive + "/"):
                    full_path = os.path.join(drive + "/", entry)
                    if os.path.isdir(full_path):
                        kg_dir = os.path.join(full_path, "KGMusic")
                        if os.path.isdir(kg_dir):
                            exe = self._find_kugou_in_dir(kg_dir)
                            if exe:
                                self.kugou_exe = exe
                                return exe
            except Exception:
                continue

        if exe_path:
            logger.info(f"自动检索到酷狗：{exe_path}")
            return exe_path
        logger.warning("自动检索酷狗失败")
        return ""

    def set_manual_kugou_path(self, folder_path: str) -> bool:
        """手动设置酷狗目录"""
        exe_path = self._find_kugou_in_dir(folder_path)
        if exe_path:
            self.kugou_exe = exe_path
            return True
        return False

    def is_kugou_running(self) -> bool:
        """检测酷狗是否运行"""
        for proc in psutil.process_iter(["name"]):
            if proc.info["name"] and proc.info["name"].lower() == "kugou.exe":
                return True
        return False

    def launch_kugou(self):
        if not self.is_kugou_running() and os.path.exists(self.kugou_exe):
            logger.info("启动酷狗程序...")
            subprocess.Popen(self.kugou_exe)
            time.sleep(3)
            logger.info("酷狗已启动")

    def get_all_kgg_files(self, split_folder_list: list) -> list:
        """获取所有分片下的kgg文件列表"""
        all_kgg = []
        for split_dir in split_folder_list:
            encrypt_dir = os.path.join(split_dir, "encrypt_kugou")
            if not os.path.isdir(encrypt_dir):
                continue
            for f in os.listdir(encrypt_dir):
                if f.lower().endswith(".kgg"):
                    all_kgg.append(os.path.join(encrypt_dir, f))
        return all_kgg

    def play_single_kgg(self, file_path: str):
        """播放单个kgg文件（唤起系统默认程序）"""
        if os.path.exists(file_path):
            os.startfile(file_path)