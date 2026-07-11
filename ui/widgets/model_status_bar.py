"""
后台下载进度条（主窗口右下角）
功能：
    - 显示当前下载进度
    - 支持取消下载
    - 下载完成后自动隐藏
"""

from PySide6.QtWidgets import QWidget, QHBoxLayout, QLabel, QProgressBar, QPushButton
from PySide6.QtCore import Qt, QTimer

from core.download.model_downloader import ModelDownloadManager
from core.utils.logger_config import get_logger

logger = get_logger(__name__)


class ModelStatusBar(QWidget):
    """后台下载进度条（主窗口右下角）"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.manager = ModelDownloadManager.instance()
        self._current_model = None
        self.setVisible(False)
        self.setFixedHeight(40)
        self.setMinimumWidth(300)

        # ---- UI ----
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 6, 12, 6)
        layout.setSpacing(10)

        # 图标 + 文字
        self.icon_label = QLabel("⬇️")
        self.icon_label.setStyleSheet("font-size: 14px;")
        layout.addWidget(self.icon_label)

        self.model_label = QLabel("模型")
        self.model_label.setStyleSheet("font-weight: bold; color: #1f2937;")
        self.model_label.setMinimumWidth(40)
        layout.addWidget(self.model_label)

        # 进度条
        self.progress_bar = QProgressBar()
        self.progress_bar.setFixedWidth(160)
        self.progress_bar.setFixedHeight(6)
        self.progress_bar.setTextVisible(False)
        layout.addWidget(self.progress_bar)

        # 百分比
        self.percent_label = QLabel("0%")
        self.percent_label.setStyleSheet("color: #667085; font-size: 11px;")
        self.percent_label.setMinimumWidth(40)
        layout.addWidget(self.percent_label)

        # 取消按钮
        self.cancel_btn = QPushButton("×")
        self.cancel_btn.setFixedSize(20, 20)
        self.cancel_btn.setStyleSheet("""
            QPushButton {
                background: transparent;
                border: none;
                font-size: 16px;
                color: #9ca3af;
            }
            QPushButton:hover {
                color: #ef4444;
            }
        """)
        self.cancel_btn.clicked.connect(self._on_cancel)
        layout.addWidget(self.cancel_btn)

        # 样式
        self.setStyleSheet("""
            ModelStatusBar {
                background-color: #ffffff;
                border: 1px solid #e5e7eb;
                border-radius: 8px;
            }
        """)

        # ---- 绑定信号 ----
        self.manager.progress.connect(self._on_progress)
        self.manager.status.connect(self._on_status)
        self.manager.finished.connect(self._on_finished)
        self.manager.error.connect(self._on_error)

    def _on_progress(self, model_name: str, received: int, total: int):
        self._current_model = model_name
        self.setVisible(True)
        if total > 0:
            percent = int(received * 100 / total)
            self.progress_bar.setValue(percent)
            self.percent_label.setText(f"{percent}%")
        # 更新模型名
        self.model_label.setText(model_name)

    def _on_status(self, model_name: str, text: str):
        self._current_model = model_name
        self.setVisible(True)
        # 状态文字已在弹窗中显示，状态条不需要重复显示

    def _on_finished(self, model_name: str, file_path: str):
        if self._current_model != model_name:
            return
        self.progress_bar.setValue(100)
        self.percent_label.setText("100%")
        QTimer.singleShot(2000, self.hide)

    def _on_error(self, model_name: str, error_msg: str):
        if self._current_model != model_name:
            return
        self.setVisible(False)

    def _on_cancel(self):
        """取消下载"""
        if self.manager.is_downloading():
            self.manager.cancel_download()
        self.hide()

    def reposition(self):
        """重新定位到主窗口右下角"""
        if not self.parent():
            return
        parent_rect = self.parent().geometry()
        x = parent_rect.width() - self.width() - 20
        y = parent_rect.height() - self.height() - 20
        self.move(x, y)

    def showEvent(self, event):
        """显示时重新定位"""
        self.reposition()
        super().showEvent(event)

    def hide(self):
        """隐藏并重置进度"""
        super().hide()
        self.progress_bar.setValue(0)
        self.percent_label.setText("0%")
        self._current_model = None