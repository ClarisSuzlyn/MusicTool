import os

from PySide6.QtCore import QObject, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QWidget, QFileDialog, QApplication

from ui.common.feedback_helper import FeedbackHelper
from ui.pages.convert_page import ConvertPage
from core import GeneralTranscoder
from PySide6.QtCore import QThread, Signal, QMutex, QMutexLocker
from core.utils.logger_config import get_logger
logger = get_logger(__name__)

# 通用格式转换控制器（Tab2）
class GeneralConvertWorker(QThread):
    """通用格式转换后台线程"""
    progress_signal = Signal(int, str)
    finished_signal = Signal(str)
    error_signal = Signal(str)

    def __init__(self, transcoder, source_dir, out_dir, target_fmt, bitrate):
        super().__init__()
        self.transcoder = transcoder
        self.source_dir = source_dir
        self.out_dir = out_dir
        self.target_fmt = target_fmt
        self.bitrate = bitrate
        self._is_stop = False
        self.lock = QMutex()

    def stop(self):
        with QMutexLocker(self.lock):
            self._is_stop = True

    def run(self):
        try:
            def progress_cb(percent, msg):
                with QMutexLocker(self.lock):
                    if self._is_stop:
                        return
                self.progress_signal.emit(percent, msg)

            result = self.transcoder.batch_transcode(
                self.source_dir,
                self.out_dir,
                self.target_fmt,
                self.bitrate,
                progress_cb,
                check_cancel=lambda: self._is_stop
            )
            if not self._is_stop:
                self.finished_signal.emit(result)
            else:
                self.finished_signal.emit("已取消")
        except Exception as e:
            self.error_signal.emit(str(e))


class GeneralConvertController(QObject):
    """通用格式转换控制器"""

    def __init__(self, page: ConvertPage, parent_window: QWidget):
        super().__init__(parent_window)
        self.page = page
        self.parent = parent_window

        self.general_transcoder = GeneralTranscoder()
        self.worker = None  # ← 添加这行
        self._bind_signals()

    def _bind_signals(self):
        """绑定页面信号到控制器方法"""
        self.page.browse_gen_source_signal.connect(self._choose_gen_source_dir)
        self.page.open_gen_source_signal.connect(self._open_gen_source_dir)
        self.page.browse_gen_output_signal.connect(self._choose_gen_output_dir)
        self.page.open_gen_output_signal.connect(self._open_gen_output_dir)
        self.page.start_gen_transcode_signal.connect(self._run_general_transcode)
        self.page.cancel_gen_transcode_signal.connect(self._cancel_general_transcode)
    # ============================================================
    # 1. 路径选择
    # ============================================================

    def _choose_gen_source_dir(self):
        dir_path = QFileDialog.getExistingDirectory(self.parent, "选择原始音频文件夹")
        if dir_path:
            self.page.edit_gen_source.setText(dir_path)

    def _open_gen_source_dir(self):
        path = self.page.edit_gen_source.text().strip()
        if os.path.isdir(path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        else:
            FeedbackHelper.show_warn(self.parent, "文件夹路径无效")

    def _choose_gen_output_dir(self):
        """浏览选择输出根目录，自动拼接 {源文件夹名}_转换 子文件夹"""
        # 获取当前源文件夹路径
        source_dir = self.page.edit_gen_source.text().strip()
        if not os.path.isdir(source_dir):
            FeedbackHelper.show_warn(self.parent, "请先选择源音乐文件夹")
            return

        # 弹出根目录选择对话框
        root_dir = QFileDialog.getExistingDirectory(
            self.parent,
            "选择输出根目录",
            self.page.edit_gen_output.text().strip() or os.getcwd()
        )
        if not root_dir:
            return

        # 从源文件夹路径提取文件夹名，拼接 _转换 后缀
        source_basename = os.path.basename(source_dir)
        folder_name = f"{source_basename}_转换"
        full_path = os.path.join(root_dir, folder_name)

        # ===== 新增：统一路径分隔符为正斜杠 =====
        full_path = full_path.replace('\\', '/')
        # =====================================

        # 显示完整路径到输入框
        self.page.edit_gen_output.setText(full_path)

    def _open_gen_output_dir(self):
        path = self.page.edit_gen_output.text().strip()
        if os.path.isdir(path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        else:
            FeedbackHelper.show_warn(self.parent, "文件夹路径无效")

    # ============================================================
    # 2. 执行转换
    # ============================================================

    def _run_general_transcode(self):
        source_dir = self.page.edit_gen_source.text().strip()
        out_dir = self.page.edit_gen_output.text().strip()

        if not os.path.isdir(source_dir):
            FeedbackHelper.show_warn(self.parent, "请选择有效的原始音频文件夹")
            return
        if not out_dir:
            FeedbackHelper.show_warn(self.parent, "请设置输出文件夹路径")
            return

        target_fmt = self.page.combo_gen_target_fmt.currentText().lower()
        bitrate = self.page.combo_gen_bitrate.currentText()
        if target_fmt == "flac":
            bitrate = "无损"

        # 禁用按钮，启动 Worker
        self.page.btn_start_gen_transcode.setEnabled(False)
        self.page.btn_start_gen_transcode.setText("转换中...")
        self.page.btn_cancel_gen_transcode.setEnabled(True)  # ← 启用取消按钮
        self.page.gen_progress_bar.setValue(0)
        self.page.text_gen_log.clear()
        self.page.append_gen_log("开始批量格式转换...")

        self.worker = GeneralConvertWorker(
            self.general_transcoder,
            source_dir,
            out_dir,
            target_fmt,
            bitrate
        )
        self.worker.progress_signal.connect(self._on_gen_progress)
        self.worker.finished_signal.connect(self._on_gen_finished)
        self.worker.error_signal.connect(self._on_gen_error)
        self.worker.start()

        from core.utils.path_utils import normalize_path
        logger.info(f"通用转换线程启动，源：{normalize_path(source_dir)}，目标：{target_fmt}")

    def _cancel_general_transcode(self):
        """取消通用格式转换"""
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            self.page.btn_cancel_gen_transcode.setEnabled(False)
            self.page.append_gen_log("正在取消转换...")
            logger.info("用户请求取消通用格式转换")
        else:
            FeedbackHelper.show_warn(self.parent, "没有正在进行的转换任务")

    def _on_gen_progress(self, percent, msg):
        """更新转换进度"""
        self.page.set_gen_progress(percent, msg)
        self.page.append_gen_log(msg)

    def _on_gen_finished(self, result):
        """转换完成"""
        self.page.btn_start_gen_transcode.setEnabled(True)
        self.page.btn_start_gen_transcode.setText("开始转换")
        self.page.btn_cancel_gen_transcode.setEnabled(False)

        if "已取消" in result:
            self.page.append_gen_log("转换已取消")
            FeedbackHelper.show_warn(self.parent, "转换已取消")
        else:
            self.page.gen_progress_bar.setValue(100)
            self.page.append_gen_log(f"\n✅ {result}")
            FeedbackHelper.show_success(self.parent, "批量转换完成，详情查看日志")

    def _on_gen_error(self, err_msg):
        """转换出错"""
        self.page.btn_start_gen_transcode.setEnabled(True)
        self.page.btn_start_gen_transcode.setText("开始转换")
        self.page.btn_cancel_gen_transcode.setEnabled(False)
        self.page.append_gen_log(f"\n❌ 错误：{err_msg}")
        FeedbackHelper.show_error(self.parent, f"转换出错：{err_msg}")