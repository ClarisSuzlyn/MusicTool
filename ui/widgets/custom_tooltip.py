from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter, QColor, QPainterPath
from PySide6.QtWidgets import QVBoxLayout, QLabel, QDialog

class CustomToolTip(QDialog):
    def __init__(self, text):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(130, 38)
        layout = QVBoxLayout()
        # 修复：四个边距 左、上、右、下
        layout.setContentsMargins(0, 0, 0, 0)
        tip_label = QLabel(text)
        tip_label.setAlignment(Qt.AlignCenter)
        tip_label.setStyleSheet("font-size:12px; color:#1d2129;")
        layout.addWidget(tip_label)
        self.setLayout(layout)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        draw_rect = self.rect().adjusted(1, 1, -1, -1)
        round_path = QPainterPath()
        round_path.addRoundedRect(draw_rect, 6, 6)
        painter.fillPath(round_path, QColor("#ffffff"))
        painter.strokePath(round_path, QColor("#e5e7eb"))