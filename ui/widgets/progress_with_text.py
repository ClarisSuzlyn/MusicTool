from PySide6.QtWidgets import QProgressBar, QVBoxLayout, QWidget, QLabel
from PySide6.QtCore import Qt, QSize
from enum import Enum


class ProgressDisplayMode(Enum):
    """进度条显示模式"""
    OVERLAY = "overlay"   # 状态文字覆盖在进度条中间
    BOTTOM = "bottom"     # 状态文字显示在进度条下方


class ProgressWithText(QWidget):
    """
    带文字显示的进度条组件
    支持两种显示模式：
        - overlay: 状态文字覆盖在进度条中间
        - bottom:  状态文字显示在进度条下方
    """

    def __init__(self, parent=None, display_mode: ProgressDisplayMode = ProgressDisplayMode.OVERLAY):
        super().__init__(parent)
        self._display_mode = display_mode
        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        if self._display_mode == ProgressDisplayMode.OVERLAY:
            # 覆盖模式：状态标签作为进度条的子控件
            self._init_overlay_mode(layout)
        else:
            # 底部模式：状态标签在进度条下方
            self._init_bottom_mode(layout)

    def _init_overlay_mode(self, layout):
        self.progress_bar = QProgressBar()
        self.progress_bar.setMinimumHeight(22)
        self.progress_bar.setValue(0)
        self.progress_bar.setAlignment(Qt.AlignCenter)
        self.progress_bar.setStyleSheet("""
            QProgressBar {
                border: none;
                border-radius: 4px;
                background-color: #e5e7eb;
                text-align: center;
                color: #000000;          /* 字体黑色 */
                font-size: 12px;
                font-weight: bold;
            }
            QProgressBar::chunk {
                background-color: #66BB6A;  /* 浅绿色 */
                border-radius: 4px;
            }
        """)
        layout.addWidget(self.progress_bar)

        self.status_label = QLabel(self.progress_bar)
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setStyleSheet("""
            QLabel {
                background-color: transparent;
                color: #000000;          /* 字体黑色 */
                font-size: 12px;
                font-weight: bold;
            }
        """)
        self.status_label.setVisible(False)
        self.progress_bar.resizeEvent = self._on_progress_resize

    def _init_bottom_mode(self, layout):
        self.progress_bar = QProgressBar()
        self.progress_bar.setMinimumHeight(22)
        self.progress_bar.setValue(0)
        self.progress_bar.setAlignment(Qt.AlignCenter)
        self.progress_bar.setStyleSheet("""
            QProgressBar {
                border: none;
                border-radius: 4px;
                background-color: #e5e7eb;
                text-align: center;
                color: #000000;          /* 字体黑色 */
                font-size: 12px;
                font-weight: bold;
            }
            QProgressBar::chunk {
                background-color: #66BB6A;  /* 浅绿色 */
                border-radius: 4px;
            }
        """)
        layout.addWidget(self.progress_bar)

        self.status_label = QLabel("")
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setStyleSheet("color: #000000; font-size: 11px; padding-top: 2px;") #/ * 字体黑色 * /
        self.status_label.setVisible(False)
        layout.addWidget(self.status_label)

    def _on_progress_resize(self, event):
        """进度条大小变化时同步标签大小（仅覆盖模式）"""
        if self._display_mode == ProgressDisplayMode.OVERLAY:
            self.status_label.setGeometry(self.progress_bar.rect())
            self.status_label.setVisible(self.status_label.isVisible())

    # ============================================================
    # 公开方法
    # ============================================================

    def setDisplayMode(self, mode: ProgressDisplayMode):
        """切换显示模式（需要在创建时确定，不支持运行时切换）"""
        # 为了简化，不实现运行时切换，因为需要重建布局
        pass

    def setValue(self, value: int):
        self.progress_bar.setValue(value)

    def value(self) -> int:
        return self.progress_bar.value()

    def setRange(self, minimum: int, maximum: int):
        self.progress_bar.setRange(minimum, maximum)

    def setMinimum(self, minimum: int):
        self.progress_bar.setMinimum(minimum)

    def setMaximum(self, maximum: int):
        self.progress_bar.setMaximum(maximum)

    def setFormat(self, format_str: str):
        """设置进度条上的文字格式（如 '%p%' 或 '正在处理 %p%'）"""
        self.progress_bar.setFormat(format_str)

    def setTextVisible(self, visible: bool):
        """控制进度条上的文字是否显示"""
        self.progress_bar.setTextVisible(visible)

    def setStatus(self, text: str):
        """
        设置状态文字
        - overlay 模式：显示在进度条中间，覆盖百分比
        - bottom 模式：显示在进度条下方
        """
        if text:
            self.status_label.setText(text)
            self.status_label.setVisible(True)
            # 覆盖模式：隐藏进度条自带的百分比
            if self._display_mode == ProgressDisplayMode.OVERLAY:
                self.status_label.setGeometry(self.progress_bar.rect())
                self.progress_bar.setTextVisible(False)
        else:
            self.status_label.setVisible(False)
            if self._display_mode == ProgressDisplayMode.OVERLAY:
                self.progress_bar.setTextVisible(True)

    def setProgress(self, percent: int, status: str = ""):
        """便捷方法：同时设置进度和状态文字"""
        self.setValue(percent)
        if status:
            self.setStatus(status)
        else:
            self.setStatus("")

    def reset(self):
        """重置进度条和状态"""
        self.setValue(0)
        self.setStatus("")

    def sizeHint(self):
        return QSize(200, 22 if self._display_mode == ProgressDisplayMode.OVERLAY else 22 + 18)