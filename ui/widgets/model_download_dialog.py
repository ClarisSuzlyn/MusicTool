"""
模型下载弹窗（Fluent 风格，订阅管理器信号）
功能：
    - 显示下载进度
    - 支持"后台下载"（关闭弹窗继续下载）
    - 下载完成后自动关闭
"""

from PySide6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont

from qfluentwidgets import BodyLabel

from core.download.model_downloader import ModelDownloadManager, WHISPER_MODELS
from core.utils.logger_config import get_logger

logger = get_logger(__name__)


class ModelDownloadDialog(QDialog):
    """模型下载弹窗"""

    def __init__(self, model_name: str, parent=None):
        super().__init__(parent)
        self.model_name = model_name
        self.manager = ModelDownloadManager.instance()
        self._is_background = False

        # ---- UI 设置 ----
        self.setWindowTitle("下载模型")
        self.setModal(True)
        self.setFixedSize(400, 220)

        # 主布局
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(20, 18, 20, 18)

        # 标题
        title_label = QLabel(f"⏬ 下载模型: {model_name}")
        title_label.setFont(QFont("Microsoft YaHei", 14, QFont.Bold))
        layout.addWidget(title_label)

        # 说明文字
        size_mb = WHISPER_MODELS.get(model_name, {}).get("size", 0) / 1024 / 1024
        desc_label = BodyLabel(f"大小约 {size_mb:.0f} MB，下载完成后自动加载")
        layout.addWidget(desc_label)

        # 进度条
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setMinimumHeight(22)
        layout.addWidget(self.progress_bar)

        # 状态文字
        self.status_label = BodyLabel("准备下载...")
        self.status_label.setStyleSheet("color: #667085;")
        layout.addWidget(self.status_label)

        # 按钮区
        btn_layout = QHBoxLayout()
        self.background_btn = QPushButton("后台下载")
        self.background_btn.setObjectName("primaryBtn")
        self.background_btn.setFixedWidth(100)
        self.cancel_btn = QPushButton("取消")

        btn_layout.addStretch()
        btn_layout.addWidget(self.background_btn)
        btn_layout.addWidget(self.cancel_btn)
        layout.addLayout(btn_layout)

        # ---- 绑定信号 ----
        self._connect_signals()

        # ---- 按钮事件 ----
        self.background_btn.clicked.connect(self._on_background)
        self.cancel_btn.clicked.connect(self._on_cancel)

        # ---- 启动下载 ----
        self.manager.start_download(model_name)

    def _connect_signals(self):
        """连接管理器的信号"""
        self.manager.progress.connect(self._on_progress)
        self.manager.status.connect(self._on_status)
        self.manager.finished.connect(self._on_finished)
        self.manager.error.connect(self._on_error)

    def _on_progress(self, model_name: str, received: int, total: int):
        if model_name != self.model_name:
            return
        if total > 0:
            percent = int(received * 100 / total)
            self.progress_bar.setValue(percent)

    def _on_status(self, model_name: str, text: str):
        if model_name != self.model_name:
            return
        self.status_label.setText(text)

    def _on_finished(self, model_name: str, file_path: str):
        if model_name != self.model_name:
            return
        self.progress_bar.setValue(100)
        self.status_label.setText("✅ 下载完成")
        self.background_btn.setEnabled(False)
        self.cancel_btn.setText("关闭")
        QTimer.singleShot(500, self.accept)

    def _on_error(self, model_name: str, error_msg: str):
        if model_name != self.model_name:
            return
        self.status_label.setText(f"❌ {error_msg}")
        self.background_btn.setEnabled(False)
        self.cancel_btn.setText("关闭")

    def _on_cancel(self):
        """取消下载"""
        if self.manager.is_downloading():
            self.manager.cancel_download()
        # 如果下载已完成，直接关闭
        self.reject()

    def _on_background(self):
        """切换到后台下载"""
        self._is_background = True
        self.accept()

    def is_background_mode(self) -> bool:
        """是否为后台模式"""
        return self._is_background