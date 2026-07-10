from PySide6.QtWidgets import QVBoxLayout, QHBoxLayout, QFileDialog
from PySide6.QtCore import Signal
from qfluentwidgets import CardWidget, BodyLabel, PushButton, TextEdit


class PlaylistInputCard(CardWidget):
    """
    歌单输入卡片（A/B 通用）
    信号：
        file_selected(str)   - 用户选择了文件（路径）
        text_modified()      - 用户手动编辑了文本
    """
    file_selected = Signal(str)
    text_modified = Signal()

    def __init__(self, parent=None, card_title: str = ""):
        super().__init__(parent)
        self.setMinimumHeight(180)
        self._init_ui(card_title)
        self._bind_signals()

    def _init_ui(self, card_title: str):
        vlayout = QVBoxLayout(self)
        vlayout.setSpacing(3)  # 4→3，更小间距，内部内容向上靠拢
        vlayout.setContentsMargins(8, 6, 8, 6)

        # 标题 + 状态
        header = QHBoxLayout()
        self.label_title = BodyLabel(f"📂 {card_title}")
        # self.label_title.setStyleSheet("font-weight: bold; color: #1f2937;")
        self.status_label = BodyLabel("(未加载)")
        # self.status_label.setStyleSheet("color: #9ca3af; font-size: 12px;")
        header.addWidget(self.label_title)
        header.addWidget(self.status_label)
        header.addStretch()
        vlayout.addLayout(header)

        # 导入按钮
        btn_row = QHBoxLayout()
        self.btn_import = PushButton("选择文件导入")
        # self.btn_import.setFixedWidth(140)
        btn_row.addWidget(self.btn_import)
        btn_row.addStretch()
        vlayout.addLayout(btn_row)

        # 文本框
        self.text_edit = TextEdit()
        self.text_edit.setPlaceholderText(
            "支持粘贴文本，或导入 .txt / .xlsx / .csv 文件\n格式：歌曲名 - 歌手"
        )
        self.text_edit.setMinimumHeight(120)
        vlayout.addWidget(self.text_edit)

    def _bind_signals(self):
        self.text_edit.textChanged.connect(self.text_modified)
        # 按钮点击由外部 main_window.py 控制，避免重复弹窗
        # self.btn_import.clicked.connect(self._on_import_click)  # ❌ 已移除

    def _on_import_click(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "选择歌单文件",
            "./",
            "文本表格 (*.txt *.csv *.xlsx);;所有文件 (*)"
        )
        if path:
            self.file_selected.emit(path)

    # ---- 对外接口 ----
    def set_status_text(self, text: str):
        self.status_label.setText(text)

    def get_text(self) -> str:
        return self.text_edit.toPlainText()

    def set_text(self, raw: str):
        self.text_edit.setPlainText(raw)

    def clear(self):
        self.text_edit.clear()
        self.set_status_text("(未加载)")