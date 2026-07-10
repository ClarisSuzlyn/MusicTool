import os
import win32gui
from PySide6.QtCore import QObject, QUrl, QThread, Signal, QMutex, QMutexLocker
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QWidget, QFileDialog, QApplication
import psutil

from ui.common.feedback_helper import FeedbackHelper
from ui.pages.convert_page import ConvertPage
from core.utils.logger_config import get_logger
from core import (
    AudioSorter, KuGouPlayerHelper, KugoConvertClient,
    AudioQualityScanner, clean_all_sort_temp
)
logger = get_logger(__name__)

# ============================================================
# 1. 酷狗状态检测工具函数
# ============================================================
# 酷狗加密转换控制器（Tab1）
def is_kugou_running() -> bool:
    """
    检测酷狗进程是否存在
    遍历系统进程，查找进程名包含 'kugou' 的进程
    """
    try:
        for proc in psutil.process_iter(['name']):
            proc_name = proc.info['name'].lower()
            if "kugou" in proc_name:
                return True
        return False
    except Exception:
        return False

def get_kugou_window_title() -> str:
    """
    获取酷狗窗口标题
    用于判断是否正在播放歌曲
    """
    try:
        hwnd = None
        # 尝试多种窗口类名
        class_names = ["KGMusicDlg", "KuGou", "KugouMusic", "Afx"]
        for class_name in class_names:
            hwnd = win32gui.FindWindow(class_name, None)
            if hwnd:
                break

        if not hwnd:
            # 用窗口标题查找
            titles = ["酷狗音乐", "KuGou", "酷狗"]
            for title in titles:
                hwnd = win32gui.FindWindow(None, title)
                if hwnd:
                    break

        if hwnd:
            return win32gui.GetWindowText(hwnd)
        return ""
    except Exception:
        return ""

def is_kugou_playing() -> bool:
    """
    通过窗口标题判断酷狗是否正在播放
    如果窗口标题包含歌曲名（非纯标题），则认为正在播放
    """
    title = get_kugou_window_title()
    if not title:
        return False
    # 如果标题不是单纯的 "酷狗音乐"，说明正在播放歌曲
    if "酷狗音乐" == title.strip() or "KuGou" == title.strip():
        return False
    return True

# ============================================================
# 2. 播放工作线程
# ============================================================
# ---- Worker 线程 ----
class PlayWorker(QThread):
    """KGG 批量播放工作线程"""
    progress_signal = Signal(int, str)
    finished_signal = Signal(str)

    def __init__(self, helper, split_folder_list):
        super().__init__()
        self.helper = helper
        self.split_folder_list = split_folder_list
        self._is_paused = False
        self._is_stop = False
        self.lock = QMutex()

    def pause(self):
        with QMutexLocker(self.lock):
            self._is_paused = True

    def resume(self):
        with QMutexLocker(self.lock):
            self._is_paused = False

    def stop_task(self):
        with QMutexLocker(self.lock):
            self._is_stop = True
            self._is_paused = False

    def run(self):
        # 确保酷狗已启动
        self.helper.launch_kugou()
        file_list = self.helper.get_all_kgg_files(self.split_folder_list)
        total = len(file_list)

        if total == 0:
            self.finished_signal.emit("所有分片未检测到kgg文件，无需播放")
            return

        for idx, kgg_path in enumerate(file_list):
            # 检查取消标志
            with QMutexLocker(self.lock):
                if self._is_stop:
                    self.finished_signal.emit(f"已手动取消，已播放 {idx} 首")
                    return

            # 暂停等待
            while True:
                with QMutexLocker(self.lock):
                    if not self._is_paused and not self._is_stop:
                        break
                    if self._is_stop:
                        self.finished_signal.emit(f"已手动取消，已播放 {idx} 首")
                        return
                self.msleep(200)

            # 播放当前文件
            percent = int((idx + 1) / total * 100)
            file_name = os.path.basename(kgg_path)
            msg = f"{idx + 1}/{total} - {file_name}"
            self.progress_signal.emit(percent, msg)

            # 打开KGG文件（酷狗会自动播放）
            self.helper.play_single_kgg(kgg_path)

            # 等待播放完成（根据配置的播放时长）
            sleep_cycles = self.helper.play_sleep_sec * 5
            for _ in range(sleep_cycles):
                with QMutexLocker(self.lock):
                    if self._is_stop or self._is_paused:
                        break
                self.msleep(200)

        self.finished_signal.emit(f"批量播放完成，共缓存{total}首KGG文件")


class KugouConvertController(QObject):
    """酷狗加密转换控制器"""

    def __init__(self, page: ConvertPage, parent_window: QWidget):
        super().__init__(parent_window)
        self.page = page
        self.parent = parent_window

        # 状态变量
        self.split_folder_list = []
        self.audio_sorter = None
        self.kugou_helper = KuGouPlayerHelper()
        self.convert_client = KugoConvertClient()
        self.quality_scanner = AudioQualityScanner()
        self.play_worker = None

        # ===== 播放状态管理 =====
        self.is_playing = False      # 期望酷狗处于播放状态
        self.is_paused = False       # 是否用户主动暂停

        self._bind_signals()

    def _bind_signals(self):
        """绑定页面信号到控制器方法"""
        self.page.browse_source_signal.connect(self._choose_source_dir)
        self.page.open_source_signal.connect(self._open_source_dir)
        self.page.sort_audio_signal.connect(self._run_audio_sort)
        self.page.clean_temp_signal.connect(self._clean_temp_folder)
        self.page.scan_kugou_signal.connect(self._scan_kugou_auto)
        self.page.manual_kugou_signal.connect(self._select_kugou_folder)
        self.page.batch_play_kgg_signal.connect(self._run_batch_play_kgg)
        self.page.launch_convert_signal.connect(self._launch_convert_tool)
        self.page.browse_decode_dir_signal.connect(self._choose_decode_output_dir)
        self.page.scan_quality_signal.connect(self._scan_audio_quality)
        self.page.play_pause_signal.connect(self._toggle_play_pause)
        self.page.play_cancel_signal.connect(self._cancel_play)

    # ============================================================
    # 1. 源文件夹选择
    # ============================================================

    def _choose_source_dir(self):
        dir_path = QFileDialog.getExistingDirectory(self.parent, "选择原始音乐文件夹")
        if dir_path:
            self.page.edit_convert_source.setText(dir_path)

    def _open_source_dir(self):
        path = self.page.edit_convert_source.text().strip()
        if os.path.isdir(path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        else:
            FeedbackHelper.show_warn(self.parent, "文件夹路径无效")

    # ============================================================
    # 2. 文件分片分类
    # ============================================================

    def _run_audio_sort(self):
        source_dir = self.page.edit_convert_source.text().strip()
        if not os.path.isdir(source_dir):
            FeedbackHelper.show_warn(self.parent, "请选择有效的音乐文件夹")
            return

        split_limit = int(self.page.combo_split_limit.currentText().replace("首", ""))
        copy_normal = self.page.check_copy_normal.isChecked()
        self.audio_sorter = AudioSorter(source_dir, split_limit, copy_normal)

        self.page.append_convert_log("开始扫描并分类音频文件...")
        self.page.sort_progress_bar.setValue(0)

        def progress_cb(percent, msg):
            self.page.set_sort_progress(percent, msg)
            QApplication.processEvents()

        try:
            self.split_folder_list, result_msg = self.audio_sorter.split_and_copy(progress_cb)
            self.page.append_convert_log(result_msg)
            self.page.append_convert_log("生成的分片文件夹列表：")
            for folder in self.split_folder_list:
                self.page.append_convert_log(f"  {folder}")
                logger.info(f"[分类] 分片文件夹：{folder}")
            FeedbackHelper.show_success(self.parent, f"文件分类完成\n{result_msg}")
        except Exception as e:
            FeedbackHelper.show_error(self.parent, f"分类出错：{str(e)}")
            self.page.append_convert_log(f"错误：{str(e)}")

    def _clean_temp_folder(self):
        source_dir = self.page.edit_convert_source.text().strip()
        if not os.path.isdir(source_dir):
            FeedbackHelper.show_warn(self.parent, "请先选择源音乐文件夹")
            return

        reply = FeedbackHelper.show_confirm(
            self.parent,
            "确认清理",
            "确认删除所有分类临时副本文件夹？\n原始音乐文件和转换完成的成品不会被删除"
        )
        if not reply:
            return

        try:
            count = clean_all_sort_temp(source_dir)
            self.split_folder_list = []
            self.page.append_convert_log(f"清理完成，共删除 {count} 个临时分片文件夹")
            FeedbackHelper.show_success(self.parent, f"已清理 {count} 个临时分片文件夹")
        except Exception as e:
            FeedbackHelper.show_error(self.parent, f"清理出错：{str(e)}")

    # ============================================================
    # 3. 酷狗路径设置
    # ============================================================

    def _scan_kugou_auto(self):
        self.page.append_convert_log("正在自动检索酷狗安装目录...")
        try:
            exe_path = self.kugou_helper.auto_scan_kugou_exe()
            if exe_path:
                normalized = os.path.normpath(exe_path).replace('\\', '/')
                self.page.edit_kugou_path.setText(normalized)
                self.page.append_convert_log(f"检索成功：{normalized}")
                FeedbackHelper.show_success(self.parent, f"已找到酷狗安装目录：\n{normalized}")
            else:
                self.page.append_convert_log("自动检索失败，请手动选择酷狗安装目录")
                FeedbackHelper.show_warn(self.parent, "自动检索未找到酷狗，请手动选择安装文件夹")
        except Exception as e:
            FeedbackHelper.show_error(self.parent, f"检索失败：{str(e)}")
            self.page.append_convert_log(f"检索错误：{str(e)}")

    def _select_kugou_folder(self):
        dir_path = QFileDialog.getExistingDirectory(self.parent, "选择酷狗安装文件夹")
        if not dir_path:
            return
        ok = self.kugou_helper.set_manual_kugou_path(dir_path)
        if ok:
            path = os.path.normpath(self.kugou_helper.kugou_exe).replace('\\', '/')
            self.page.edit_kugou_path.setText(path)
            self.page.append_convert_log(f"已设置酷狗路径：{path}")
            FeedbackHelper.show_success(self.parent, f"已设置酷狗路径：{path}")
        else:
            FeedbackHelper.show_warn(self.parent, "该文件夹下未找到 KuGou.exe，请选择正确的安装目录")

    # ============================================================
    # 4. 批量播放KGG
    # 4. 核心播放控制方法
    # ============================================================
    def _send_media_key(self):
        """
        发送 Windows 媒体播放/暂停按键 (VK_MEDIA_PLAY_PAUSE = 0xB3)
        由主窗口线程执行
        """
        self.parent.safe_toggle_kugou()

    def _safe_toggle_kugou(self):
        """
        安全切换酷狗播放状态（由主窗口发送按键）
        翻转本地状态标志，发射信号让主窗口发送按键
        """
        self.is_playing = not self.is_playing
        logger.info(f"酷狗状态切换：{'播放' if self.is_playing else '暂停'}")
        self._send_media_key()

    def _run_batch_play_kgg(self):
        """开始批量播放KGG文件"""
        if not self.split_folder_list:
            FeedbackHelper.show_warn(self.parent, "请先执行文件分类，生成分片文件夹后再播放")
            return

        if not os.path.exists(self.kugou_helper.kugou_exe):
            FeedbackHelper.show_warn(self.parent, "未找到酷狗程序，请先检索或手动选择安装目录")
            return

        # 检查酷狗是否运行
        if not is_kugou_running():
            FeedbackHelper.show_warn(self.parent, "酷狗未运行，请先打开酷狗音乐")
            return

        reply = FeedbackHelper.show_confirm(
            self.parent,
            "确认播放",
            "即将依次打开所有KGG文件进行缓存密钥，期间请勿关闭酷狗\n是否继续？"
        )
        if not reply:
            return

        # 重置状态
        self.is_playing = True
        self.is_paused = False
        self.page.play_progress_bar.setValue(0)
        self.page.append_convert_log("开始批量播放KGG文件缓存密钥...")

        # 发送播放按键
        self._send_media_key()

        # 启动工作线程
        self.play_worker = PlayWorker(self.kugou_helper, self.split_folder_list)
        self.play_worker.progress_signal.connect(self._update_play_progress)
        self.play_worker.finished_signal.connect(self._play_finished)

        self.page.btn_batch_play_kgg.setEnabled(False)
        self.page.btn_play_pause.setEnabled(True)
        self.page.btn_play_cancel.setEnabled(True)
        self.page.btn_play_pause.setText("暂停")
        self.play_worker.start()

    def _update_play_progress(self, percent, msg):
        """更新播放进度"""
        self.page.set_play_progress(percent, msg)
        self.page.append_convert_log(msg)

    def _toggle_play_pause(self):
        """暂停/继续切换"""
        if not self.play_worker or not self.play_worker.isRunning():
            self.page.append_convert_log("无正在运行的播放任务")
            return

        if self.is_paused:
            # 继续播放
            self.play_worker.resume()
            self._send_media_key()
            self.is_playing = True
            self.is_paused = False
            self.page.btn_play_pause.setText("暂停")
            self.page.append_convert_log("继续播放")
        else:
            # 暂停播放
            self.play_worker.pause()
            self._send_media_key()
            self.is_playing = False
            self.is_paused = True
            self.page.btn_play_pause.setText("继续")
            self.page.append_convert_log("暂停播放")

    def _cancel_play(self):
        """取消播放"""
        if not self.play_worker:
            self.page.append_convert_log("无正在运行的播放任务")
            return

        if not self.play_worker.isRunning():
            self.page.append_convert_log("当前播放任务已结束")
            self._reset_play_buttons()
            return

        self.page.append_convert_log("正在终止批量播放任务...")
        self.play_worker.stop_task()

        if not self.play_worker.wait(2000):
            self.page.append_convert_log("[警告] 线程未正常退出，强制终止")
            self.play_worker.terminate()

        # 如果正在播放，发送暂停按键
        if self.is_playing:
            self._send_media_key()

        self.is_playing = False
        self.is_paused = False
        self._reset_play_buttons()
        self.page.append_convert_log("批量播放任务已取消")

    def _reset_play_buttons(self):
        """重置播放按钮状态"""
        self.page.btn_batch_play_kgg.setEnabled(True)
        self.page.btn_play_pause.setEnabled(False)
        self.page.btn_play_cancel.setEnabled(False)
        self.page.btn_play_pause.setText("暂停")
        self.page.play_progress_bar.reset()
        self.play_worker = None

    def _play_finished(self, msg):
        """播放完成"""
        self.page.append_convert_log(msg)

        # 如果正在播放，发送暂停按键
        if self.is_playing:
            self._send_media_key()

        self.is_playing = False
        self.is_paused = False
        self._reset_play_buttons()
        FeedbackHelper.show_success(self.parent, msg)

    # ============================================================
    # 5. 启动转换工具
    # ============================================================

    def _launch_convert_tool(self):
        ok, msg = self.convert_client.launch_convert_tool()
        self.page.append_convert_log(msg)
        if not ok:
            FeedbackHelper.show_warn(self.parent, msg)
            return
        FeedbackHelper.show_success(self.parent, msg)

    # ============================================================
    # 6. 音质检测
    # ============================================================

    def _choose_decode_output_dir(self):
        dir_path = QFileDialog.getExistingDirectory(self.parent, "选择解密后的音频输出文件夹")
        if dir_path:
            self.page.edit_decode_output.setText(dir_path)

    def _scan_audio_quality(self):
        scan_dir = self.page.edit_decode_output.text().strip()
        if not os.path.isdir(scan_dir):
            FeedbackHelper.show_warn(self.parent, "请选择有效的输出文件夹")
            return

        self.page.append_convert_log("开始批量检测音频品质...")
        self.page.text_quality_report.clear()

        def progress_cb(percent, msg):
            self.page.append_convert_log(msg)
            QApplication.processEvents()

        try:
            report = self.quality_scanner.scan_folder(scan_dir, progress_cb)
            self.page.set_quality_report(report)
            self.page.append_convert_log("音质检测完成")
            FeedbackHelper.show_success(self.parent, "音质检测完成")
        except Exception as e:
            FeedbackHelper.show_error(self.parent, f"检测出错：{str(e)}")
            self.page.append_convert_log(f"错误：{str(e)}")