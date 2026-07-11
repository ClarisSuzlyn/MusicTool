"""
模型加载弹窗（秒级消失，用于加载动画）
功能：
    - 显示模型加载进度（不确定进度条）
    - 加载完成后自动关闭
"""

from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel, QProgressBar
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont

from qfluentwidgets import BodyLabel


class ModelLoadingDialog(QDialog):
    """模型加载弹窗（秒级消失）"""

    def __init__(self, model_name: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("正在加载模型")
        self.setModal(True)
        self.setFixedSize(350, 120)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(20, 18, 20, 18)

        # 标题
        title_label = QLabel(f"🔄 正在加载模型: {model_name}")
        title_label.setFont(QFont("Microsoft YaHei", 13, QFont.Bold))
        title_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(title_label)

        # 进度条（不确定模式）
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 0)  # 不确定进度
        self.progress_bar.setFormat("加载中...")
        self.progress_bar.setMinimumHeight(22)
        layout.addWidget(self.progress_bar)

        self.status_label = BodyLabel("正在加载模型，请稍候...")
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setStyleSheet("color: #667085;")
        layout.addWidget(self.status_label)

    def close_after(self, delay_ms: int = 500):
        """延迟后自动关闭"""
        QTimer.singleShot(delay_ms, self.accept)