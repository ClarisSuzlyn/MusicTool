from PySide6.QtWidgets import QAbstractButton
from PySide6.QtCore import Qt, QRect
from PySide6.QtGui import QPainter, QColor, QPen, QBrush

class SimpleRadioButton(QAbstractButton):
    """
    自定义单选按钮
    完全可控：圆圈大小、字体大小
    可添加到 QButtonGroup 实现互斥
    """

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self.setText(text)
        self.setCheckable(True)
        self.setFixedHeight(28)
        self.setMinimumWidth(140)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        # 默认参数
        self._circle_size = 16
        self._font_size = 12
        self._text_color = "#1f2937"
        self._checked_color = "#059669"  # ← 翡翠绿（偏蓝绿）
        self._border_color = "#c0c4cc"

        self.update()

    # ===== 公开接口 =====
    def setCircleSize(self, size: int):
        self._circle_size = size
        self.update()

    def setFontSize(self, size: int):
        self._font_size = size
        self.update()

    def setCheckedColor(self, color: str):
        self._checked_color = color
        self.update()

    def setTextColor(self, color: str):
        self._text_color = color
        self.update()

    # ===== 重写 setChecked 触发重绘 =====
    def setChecked(self, checked: bool):
        super().setChecked(checked)
        self.update()

    # ===== 自定义绘制 =====
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = self.rect()

        # ---- 1. 确保圆是正方形，垂直居中 ----
        # 固定圆的大小，不管控件高度如何变化
        circle_size = self._circle_size
        # 垂直居中：顶部留白 = (控件高度 - 圆大小) / 2
        top_margin = (rect.height() - circle_size) // 2
        if top_margin < 0:
            top_margin = 0

        circle_rect = QRect(4, top_margin, circle_size, circle_size)

        # ---- 2. 绘制圆圈 ----
        if self.isChecked():
            # 选中：蓝色实心圆
            painter.setBrush(QBrush(QColor(self._checked_color)))
            painter.setPen(QPen(QColor(self._checked_color), 1))
            painter.drawEllipse(circle_rect)

            # 白色中心点（固定在圆的正中心）
            center_x = circle_rect.x() + circle_size // 2
            center_y = circle_rect.y() + circle_size // 2
            inner_radius = 4
            painter.setBrush(QBrush(Qt.GlobalColor.white))
            painter.setPen(QPen(Qt.GlobalColor.white, 1))
            painter.drawEllipse(center_x - inner_radius, center_y - inner_radius,
                                inner_radius * 2, inner_radius * 2)
        else:
            # 未选中：灰色边框空心圆
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(self._border_color), 1.5))
            painter.drawEllipse(circle_rect)

        # ---- 3. 绘制文字 ----
        text_rect = rect.adjusted(circle_size + 12, 0, -4, 0)
        painter.setPen(QColor(self._text_color))
        font = painter.font()
        font.setPointSize(self._font_size)
        painter.setFont(font)
        painter.drawText(
            text_rect,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self.text()
        )

    # ===== 重写 mousePressEvent 确保点击切换 =====
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.setChecked(not self.isChecked())
            # 注意：setChecked 会自动触发 toggled 信号，不需要手动发射 clicked
        super().mousePressEvent(event)