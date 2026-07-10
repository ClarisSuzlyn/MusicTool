from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel

class SideAvatarCard(QWidget):
    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 40, 0, 10)
        lay.setSpacing(16)
        lay.setAlignment(Qt.AlignHCenter)
        avatar = QLabel()
        avatar.setFixedSize(80, 80)
        avatar.setPixmap(QPixmap("assets/images/MT_icon_1.png").scaled(80,80,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        tip = QLabel("希望更好的明天")
        tip.setStyleSheet("font-size:14px;color:#4b5563;")
        tip.setAlignment(Qt.AlignCenter)
        lay.addWidget(avatar)
        lay.addWidget(tip)