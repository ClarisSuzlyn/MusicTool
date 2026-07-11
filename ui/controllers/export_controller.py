import os
import sys
import time
import subprocess
from PySide6.QtCore import QObject, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QWidget

import psutil

from ui.common.feedback_helper import FeedbackHelper
from ui.pages.export_page import ExportPage
from core.utils.logger_config import get_logger

logger = get_logger(__name__)

# 歌单导出控制器 - 封装酷狗工具启动/停止、歌单迁移网站跳转
class ExportController(QObject):
    """歌单导出控制器，封装酷狗导出工具的所有业务逻辑"""

    def __init__(self, page: ExportPage, parent_window: QWidget):
        super().__init__(parent_window)
        self.page = page
        self.parent = parent_window

        # 酷狗导出工具进程管理
        self.kugou_exporter_process = None
        self.kugou_exporter_pid = None
        self.kugou_tool_running = False

        # 绑定页面信号
        self._bind_signals()

    def _bind_signals(self):
        """绑定页面按钮信号到控制器方法"""
        self.page.btn_toggle_kugou.clicked.connect(self._toggle_kugou_tool)
        self.page.btn_open_other.clicked.connect(self._open_migrate_site)

    # ============================================================
    # 1. 酷狗导出工具控制（主入口）
    # ============================================================

    def _toggle_kugou_tool(self):
        """切换启动/停止酷狗导出工具"""
        if self._is_kugou_exporter_running():
            self._stop_kugou_tool()
        else:
            self._start_kugou_tool()

    # ============================================================
    # 2. 状态检测
    # ============================================================

    def _is_kugou_exporter_running(self) -> bool:
        """检测酷狗导出工具是否在运行，并更新内部状态"""
        try:
            for proc in psutil.process_iter(['name', 'pid']):
                try:
                    if proc.info['name'] and 'kugou-exporter' in proc.info['name'].lower():
                        self.kugou_exporter_process = proc
                        self.kugou_exporter_pid = proc.info['pid']
                        return True
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
        except Exception:
            pass
        # 未找到则清理
        self.kugou_exporter_process = None
        self.kugou_exporter_pid = None
        return False

    def _update_kugou_button_state(self, running: bool):
        """更新切换按钮的外观和文本"""
        self.kugou_tool_running = running
        if running:
            self.page.btn_toggle_kugou.setText("关闭酷狗导出工具")
            self.page.btn_toggle_kugou.setObjectName("dangerBtn")
        else:
            self.page.btn_toggle_kugou.setText("启动酷狗导出工具")
            self.page.btn_toggle_kugou.setObjectName("primaryBtn")
        # 强制刷新样式
        self.page.btn_toggle_kugou.style().unpolish(self.page.btn_toggle_kugou)
        self.page.btn_toggle_kugou.style().polish(self.page.btn_toggle_kugou)
        self.page.btn_toggle_kugou.update()

    # ============================================================
    # 3. 停止酷狗导出工具
    # ============================================================

    def _stop_kugou_tool(self):
        """停止酷狗导出工具（使用 psutil）"""
        # 优先使用保存的 psutil.Process 对象
        if self.kugou_exporter_process is not None and isinstance(self.kugou_exporter_process, psutil.Process):
            try:
                if self.kugou_exporter_process.is_running():
                    self.kugou_exporter_process.terminate()
                    try:
                        self.kugou_exporter_process.wait(timeout=3)
                    except psutil.TimeoutExpired:
                        self.kugou_exporter_process.kill()
                self.kugou_exporter_process = None
                self.kugou_exporter_pid = None
                self._update_kugou_button_state(False)
                FeedbackHelper.show_success(
                    self.parent,
                    "酷狗导出工具已停止",
                    duration=2000
                )
                logger.info("酷狗导出工具已停止")
                return
            except Exception as e:
                logger.error(f"终止进程失败：{e}")
                self.kugou_exporter_process = None

        # 如果进程对象无效，通过 psutil 按名称查找（兜底）
        try:
            for proc in psutil.process_iter(['name', 'pid']):
                try:
                    if proc.info['name'] and 'kugou-exporter' in proc.info['name'].lower():
                        proc.terminate()
                        try:
                            proc.wait(timeout=3)
                        except psutil.TimeoutExpired:
                            proc.kill()
                        self._update_kugou_button_state(False)
                        FeedbackHelper.show_success(
                            self.parent,
                            "酷狗导出工具已停止",
                            duration=2000
                        )
                        logger.info("酷狗导出工具已停止")
                        return
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
        except Exception:
            pass

        FeedbackHelper.show_warn(
            self.parent,
            "未找到正在运行的酷狗导出工具",
            duration=2000
        )
        self._update_kugou_button_state(False)

    # ============================================================
    # 4. 启动酷狗导出工具
    # ============================================================

    def _start_kugou_tool(self):
        """启动酷狗导出工具"""
        # 检查是否已在运行
        if self._is_kugou_exporter_running():
            QDesktopServices.openUrl(QUrl("http://127.0.0.1:3000"))
            FeedbackHelper.show_info(
                self.parent,
                "酷狗导出工具已在运行，已打开浏览器",
                duration=2000
            )
            self._update_kugou_button_state(True)
            return

        # 检查文件是否存在（兼容开发和打包环境）
        if getattr(sys, 'frozen', False):
            base_dir = os.path.dirname(sys.executable)
        else:
            base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

        exe_path = os.path.join(base_dir, "tools", "kugou_exporter", "kugou-exporter-win-v1.1.1.exe")
        logger.info(f"酷狗导出工具路径: {exe_path}")

        if not os.path.exists(exe_path):
            logger.warning(f"酷狗导出工具不存在: {exe_path}")
            FeedbackHelper.show_warn(
                self.parent,
                "未找到酷狗导出工具程序！\n\n"
                "请将 kugou-exporter-win-v1.1.1.exe 和 config.yaml\n"
                "放入项目目录的 tools/kugou_exporter/ 文件夹中",
                duration=4000
            )
            return

        try:
            logger.info("正在启动酷狗导出工具...")
            # 启动子进程
            popen_proc = subprocess.Popen(
                [exe_path],
                cwd=os.path.dirname(exe_path),
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True
            )

            # 等待进程启动
            time.sleep(0.5)

            if popen_proc.poll() is None:
                # 进程正在运行
                self.kugou_exporter_process = psutil.Process(popen_proc.pid)
                self.kugou_exporter_pid = popen_proc.pid
                self._update_kugou_button_state(True)
                logger.info(f"酷狗导出工具进程已启动，PID: {popen_proc.pid}")

                # ---- 等待端口就绪 ----
                logger.info("正在等待服务端口 3000 就绪...")
                if self._wait_for_port(3000, timeout=8):
                    logger.info("端口 3000 已就绪，服务启动成功")
                    QTimer.singleShot(500, lambda: QDesktopServices.openUrl(QUrl("http://127.0.0.1:3000")))
                    FeedbackHelper.show_success(
                        self.parent,
                        "酷狗导出工具已启动\n"
                        "浏览器将自动打开 http://127.0.0.1:3000\n\n"
                        "请在网页中扫码登录并导出歌单",
                        duration=4000
                    )
                    logger.info("酷狗导出工具启动成功")
                else:
                    # 端口未就绪，但进程仍在运行，可能是启动缓慢或有问题
                    logger.warning("端口 3000 在 8 秒内未就绪，服务可能启动异常")
                    FeedbackHelper.show_warn(
                        self.parent,
                        "酷狗导出工具已启动，但服务端口 3000 未就绪。\n"
                        "请稍后手动访问 http://127.0.0.1:3000 检查",
                        duration=4000
                    )
            else:
                # 进程已退出，读取错误输出
                stdout, stderr = popen_proc.communicate(timeout=1)
                logger.error(f"酷狗导出工具启动后立即退出")
                if stdout:
                    logger.info(f"工具输出: {stdout}")
                if stderr:
                    logger.error(f"工具错误: {stderr}")
                self.kugou_exporter_process = None
                self.kugou_exporter_pid = None
                FeedbackHelper.show_error(
                    self.parent,
                    f"酷狗导出工具启动后立即退出，请检查程序完整性",
                    duration=3000
                )
                self._update_kugou_button_state(False)

        except Exception as e:
            logger.error(f"启动酷狗导出工具失败: {e}")
            FeedbackHelper.show_error(
                self.parent,
                f"工具启动失败：{str(e)}",
                duration=3000
            )
            self.kugou_exporter_process = None
            self.kugou_exporter_pid = None
            self._update_kugou_button_state(False)

    # ============================================================
    # 6. 端口检测工具
    # ============================================================

    def _wait_for_port(self, port: int = 3000, timeout: int = 8) -> bool:
        """
        等待指定端口可访问
        :param port: 端口号
        :param timeout: 最大等待时间（秒）
        :return: True 表示端口就绪，False 表示超时
        """
        import socket
        import time

        logger.info(f"开始检测端口 {port} 是否就绪...")
        start = time.time()
        attempt = 0

        while time.time() - start < timeout:
            attempt += 1
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(0.5)
                result = sock.connect_ex(('127.0.0.1', port))
                sock.close()
                if result == 0:
                    elapsed = time.time() - start
                    logger.info(f"端口 {port} 就绪，耗时 {elapsed:.2f} 秒")
                    return True
                else:
                    logger.debug(f"端口 {port} 尚未就绪 (尝试 {attempt})")
            except Exception as e:
                logger.debug(f"端口检测异常: {e}")

            time.sleep(0.3)

        logger.warning(f"端口 {port} 在 {timeout} 秒内未就绪")
        return False

    # ============================================================
    # 5. 打开歌单迁移网站
    # ============================================================

    def _open_migrate_site(self):
        """打开歌单迁移网站"""
        try:
            QDesktopServices.openUrl(QUrl("https://music.unmeta.cn/"))
        except Exception as e:
            FeedbackHelper.show_error(
                self.parent,
                f"无法打开浏览器：{str(e)}",
                duration=3000
            )
            logger.error(f"打开歌单迁移网站失败：{e}")