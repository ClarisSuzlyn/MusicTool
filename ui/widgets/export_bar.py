from PySide6.QtWidgets import QWidget, QHBoxLayout
from PySide6.QtCore import Signal
from qfluentwidgets import BodyLabel, ComboBox, PushButton


class ExportBar(QWidget):
    """
    底部导出栏（跨页面复用）
    信号：
        export_clicked(str)  - 用户点击导出，参数为当前选中的导出类型
    """
    export_clicked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._init_ui()
        self._bind_signals()

    def _init_ui(self):
        hlayout = QHBoxLayout(self)
        hlayout.setSpacing(20)
        hlayout.setContentsMargins(0, 0, 0, 0)

        self.label_export = BodyLabel("导出选择：")
        hlayout.addWidget(self.label_export)

        self.combo_export = ComboBox()
        # self.combo_export.setFixedWidth(200)
        self.combo_export.addItems([
            "完全重复歌曲",
            "歌单A独有歌曲",
            "歌单B独有歌曲",
            "合并歌单",
            "同名歌曲不同歌手"
        ])
        hlayout.addWidget(self.combo_export)

        hlayout.addSpacing(30)

        self.btn_export = PushButton("📥 导出为TXT")
        # self.btn_export.setFixedSize(120, 36)
        hlayout.addWidget(self.btn_export)

        hlayout.addStretch()

    def _bind_signals(self):
        self.btn_export.clicked.connect(self._on_export_click)

    def _on_export_click(self):
        self.export_clicked.emit(self.combo_export.currentText())

    def get_current_type(self) -> str:
        return self.combo_export.currentText()