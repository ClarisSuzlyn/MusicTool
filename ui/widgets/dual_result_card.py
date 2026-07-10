from PySide6.QtWidgets import QVBoxLayout, QHBoxLayout
from qfluentwidgets import CardWidget, BodyLabel, TextEdit


class DualResultCard(CardWidget):
    """
    双栏结果卡片（独有歌曲 / 同名不同歌手 共用）
    左侧显示 left_label，右侧显示 right_label
    """
    def __init__(self, parent=None, left_label: str = "", right_label: str = ""):
        super().__init__(parent)
        self._init_ui(left_label, right_label)

    def _init_ui(self, left_label: str, right_label: str):
        hlayout = QHBoxLayout(self)
        hlayout.setSpacing(12)
        hlayout.setContentsMargins(12, 10, 12, 10)

        # 左栏
        left_wrap = QVBoxLayout()
        self.left_label = BodyLabel(left_label)
        # self.left_label.setStyleSheet("font-weight: bold;")
        self.left_text = TextEdit()
        self.left_text.setReadOnly(True)
        left_wrap.addWidget(self.left_label)
        left_wrap.addWidget(self.left_text)

        # 右栏
        right_wrap = QVBoxLayout()
        self.right_label = BodyLabel(right_label)
        # self.right_label.setStyleSheet("font-weight: bold;")
        self.right_text = TextEdit()
        self.right_text.setReadOnly(True)
        right_wrap.addWidget(self.right_label)
        right_wrap.addWidget(self.right_text)

        hlayout.addLayout(left_wrap, 1)
        hlayout.addLayout(right_wrap, 1)

    def set_left_text(self, text: str):
        self.left_text.setPlainText(text)

    def set_right_text(self, text: str):
        self.right_text.setPlainText(text)

    def clear_all(self):
        self.left_text.clear()
        self.right_text.clear()