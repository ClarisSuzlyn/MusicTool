from PySide6.QtCore import QPoint, QSize
from PySide6.QtGui import QIcon, QPainter, QColor
from PySide6.QtWidgets import QPushButton
from ui.widgets.custom_tooltip import CustomToolTip

class BottomIconBtn(QPushButton):
    def __init__(self, icon, tip_text):
        super().__init__()
        self.tip = CustomToolTip(tip_text)
        self.setFixedSize(36, 36)
        self.setIconSize(QSize(20, 20))
        self.setStyleSheet("""
        BottomIconBtn {
            border: none;
            background: transparent;
            border-radius: 8px;
            outline: none;
        }
        BottomIconBtn:hover {
            background: #e0eaff;
        }
        """)
        pm = icon.icon().pixmap(self.iconSize())
        p = QPainter(pm)
        p.setCompositionMode(QPainter.CompositionMode_SourceIn)
        p.fillRect(pm.rect(), QColor("#1967d2"))
        p.end()
        self.setIcon(QIcon(pm))

    def enterEvent(self, event):
        global_pos = self.mapToGlobal(QPoint(0, self.height()))
        self.tip.move(global_pos)
        self.tip.show()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.tip.hide()
        super().leaveEvent(event)