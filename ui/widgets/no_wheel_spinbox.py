"""
no_wheel_spinbox.py - 自定义组合式微调框
右侧按钮整体圆角，与左侧输入框风格统一
接口与 QDoubleSpinBox 基本一致，可无缝替换
"""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QWidget, QHBoxLayout, QVBoxLayout, QLineEdit, QPushButton
from PySide6.QtGui import QDoubleValidator

class NoWheelDoubleSpinBox(QWidget):
    valueChanged = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._value = 0.0
        self._single_step = 0.1
        self._min = 0.0
        self._max = 99.99
        self._decimals = 2

        # ===== 整体布局 =====
        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        self.setFixedHeight(24)

        # 左侧输入框
        self.line_edit = QLineEdit()
        self.line_edit.setValidator(QDoubleValidator(self._min, self._max, self._decimals))
        self.line_edit.setText(f"{self._value:.{self._decimals}f}")
        self.line_edit.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.line_edit.setFixedHeight(24)

        # 右侧按钮整体容器（实现统一圆角）
        self.btn_container = QWidget()
        self.btn_container.setFixedSize(18, 24)
        self.btn_container.setObjectName("spinBtnContainer")
        btn_layout = QVBoxLayout(self.btn_container)
        btn_layout.setContentsMargins(0, 0, 0, 0)
        btn_layout.setSpacing(0)

        self.btn_up = QPushButton("▲")
        self.btn_up.setFixedSize(18, 12)
        self.btn_down = QPushButton("▼")
        self.btn_down.setFixedSize(18, 12)

        btn_layout.addWidget(self.btn_up)
        btn_layout.addWidget(self.btn_down)

        main_layout.addWidget(self.line_edit, 1)
        main_layout.addWidget(self.btn_container)

        # ===== 事件绑定 =====
        self.btn_up.clicked.connect(self.step_up)
        self.btn_down.clicked.connect(self.step_down)
        self.line_edit.editingFinished.connect(self._on_text_edited)

        # ===== 统一圆角样式 =====
        self.setStyleSheet("""
            /* 输入框：仅左侧圆角，右边无边框，和按钮容器无缝衔接 */
            QLineEdit {
                border: 1px solid #d0d7e3;
                border-right: none;
                border-top-left-radius: 4px;
                border-bottom-left-radius: 4px;
                padding: 0 8px;
                font-size: 11px;
                background: #ffffff;
                color: #1f2937;
                selection-background-color: #1677ff;
            }
            QLineEdit:hover { border-color: #1677ff; }
            QLineEdit:focus {
                border-color: #1677ff;
                outline: none;
            }

            /* 右侧按钮整体容器：仅右侧圆角，整体一个完整色块 */
            QWidget#spinBtnContainer {
                border: 1px solid #d0d7e3;
                border-left: none;
                border-top-right-radius: 4px;
                border-bottom-right-radius: 4px;
                background-color: #f7f8fa;
            }
            /* 输入框hover时，按钮容器边框同步变蓝，整体视觉统一 */
            QLineEdit:hover ~ QWidget#spinBtnContainer {
                border-color: #1677ff;
            }

            /* 内部按钮：无边框无圆角，完全融合在容器里 */
            QPushButton {
                border: none;
                background: transparent;
                font-size: 9px;
                color: #667085;
                padding: 0;
                margin: 0;
            }
            QPushButton:hover {
                background-color: #eef2ff;
                color: #1677ff;
            }
            QPushButton:pressed {
                background-color: #e0eaff;
            }
            /* 上按钮hover时仅顶部圆角贴合容器 */
            QPushButton:first:hover {
                border-top-right-radius: 3px;
            }
            /* 下按钮hover时仅底部圆角贴合容器 */
            QPushButton:last:hover {
                border-bottom-right-radius: 3px;
            }
        """)

    # ========== 兼容原生接口 ==========
    def value(self):
        return self._value

    def setValue(self, val: float):
        val = max(self._min, min(self._max, val))
        self._value = round(val, self._decimals)
        self.line_edit.setText(f"{self._value:.{self._decimals}f}")
        self.valueChanged.emit(self._value)

    def setRange(self, min_val: float, max_val: float):
        self._min = min_val
        self._max = max_val
        self.line_edit.validator().setRange(min_val, max_val, self._decimals)
        self.setValue(self._value)

    def setSingleStep(self, step: float):
        self._single_step = step

    def setDecimals(self, decimals: int):
        self._decimals = decimals
        self.line_edit.validator().setDecimals(decimals)
        self.line_edit.setText(f"{self._value:.{decimals}f}")

    def step_up(self):
        self.setValue(self._value + self._single_step)

    def step_down(self):
        self.setValue(self._value - self._single_step)

    def _on_text_edited(self):
        try:
            val = float(self.line_edit.text())
            self.setValue(val)
        except ValueError:
            self.line_edit.setText(f"{self._value:.{self._decimals}f}")

    def wheelEvent(self, event):
        """只有输入框聚焦时滚轮才生效，悬浮不响应"""
        if self.line_edit.hasFocus():
            if event.angleDelta().y() > 0:
                self.step_up()
            else:
                self.step_down()
            event.accept()
        else:
            event.ignore()