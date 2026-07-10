from PySide6.QtCore import Qt, Signal
from qfluentwidgets import TitleLabel, BodyLabel, PushButton, Pivot

from ui.common.feedback_helper import FeedbackHelper
from ui.widgets.playlist_input_card import PlaylistInputCard
from ui.widgets.dual_result_card import DualResultCard
from ui.widgets.export_bar import ExportBar
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QStackedWidget, QTextEdit
# 新增自定义组件导入
from ui.widgets.simple_radio import SimpleRadioButton
from PySide6.QtWidgets import QButtonGroup
from core.utils.logger_config import get_logger
logger = get_logger(__name__)

class ComparePage(QWidget):
    """
    歌单比对页面（组件组装版）
    信号：
        start_compare_signal(str)      - 开始对比（mode: name_only / strict）
        export_signal(str)             - 导出请求（导出类型）
        clear_signal()                 - 清空请求
    """
    start_compare_signal = Signal(str, str, str)  # mode, path_a, path_b  # mode
    export_signal = Signal(str)          # export_type
    clear_signal = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("comparePage")
        # 新增存储两个歌单文件路径
        self.file_a_path = ""
        self.file_b_path = ""
        self._init_ui()
        self._bind_signals()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        # 页面整体左右上下边距缩小
        layout.setContentsMargins(10, 8, 10, 8)
        # 模块之间间距缩小
        layout.setSpacing(6)

        # 页面统一加载外部抽离样式
        # 先加载全局统一控件样式（按钮/卡片/输入框全局统一）
        # self.setStyleSheet(GLOBAL_COMMON_QSS + COMPARE_PAGE_QSS)

        # ---- 标题 ----
        self.label_title = TitleLabel("歌单对比 & 去重合并工具")
        self.label_title.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.label_title)

        # ---- 匹配模式 + 清空 + 开始按钮 ----
        mode_row = QHBoxLayout()
        mode_row.setSpacing(4)  # ← 间距从 6 减到 4

        self.mode_label = BodyLabel("匹配模式：")
        mode_row.addWidget(self.mode_label)

        # 两个单选按钮
        self.radio_name = SimpleRadioButton("仅歌名匹配")
        self.radio_name.setChecked(True)
        self.radio_name.setFontSize(10)
        self.radio_name.setCircleSize(14)
        mode_row.addWidget(self.radio_name)

        self.radio_full = SimpleRadioButton("歌名+歌手匹配（严格）")
        self.radio_full.setFontSize(10)
        self.radio_full.setCircleSize(14)
        self.radio_full.setMinimumWidth(165)  # 解决文字显示不全的问题
        mode_row.addWidget(self.radio_full)

        mode_row.addStretch()

        # ---- 清空 + 开始按钮 ----
        self.btn_clear = PushButton("🗑️ 清空")
        mode_row.addWidget(self.btn_clear)

        self.btn_start = PushButton("▶ 开始对比去重")
        self.btn_start.setObjectName("primaryBtn")
        mode_row.addWidget(self.btn_start)

        layout.addLayout(mode_row)

        # ---- 互斥组（放在创建按钮之后） ----
        self.radio_group = QButtonGroup()
        self.radio_group.setExclusive(True)  # 确保互斥
        self.radio_group.addButton(self.radio_name)
        self.radio_group.addButton(self.radio_full)

        # ---- 歌单卡片 ----
        # 歌单A/B横向卡片间距缩小
        cards_row = QHBoxLayout()
        cards_row.setSpacing(6)
        self.card_a = PlaylistInputCard(card_title="歌单 A")
        self.card_b = PlaylistInputCard(card_title="歌单 B")
        cards_row.addWidget(self.card_a, 1)
        cards_row.addWidget(self.card_b, 1)
        # ===== 核心修改：卡片最小高度从 140 降到 100 =====
        self.card_a.setMinimumHeight(100)  # 原 140
        self.card_b.setMinimumHeight(100)  # 原 140
        # ================================================
        layout.addLayout(cards_row)

        # ---- Pivot 切换栏 + 堆叠内容 ----
        self.pivot = Pivot()
        self.pivot.addItem("repeat", "完全重复歌曲")
        self.pivot.addItem("only", "独有歌曲")
        self.pivot.addItem("suspect", "同名不同歌手")
        self.pivot.addItem("final", "合并歌单")
        self.pivot.setCurrentItem("repeat")
        layout.addWidget(self.pivot)  # 删除之前的 addSpacing，直接添加

        self.stacked = QStackedWidget()

        # 完全重复
        self.tab_repeat = QWidget()
        self.text_repeat = QTextEdit()
        self.text_repeat.setReadOnly(True)
        self.text_repeat.setPlaceholderText("点击「开始对比去重」后，此处显示完全重复歌曲")
        QVBoxLayout(self.tab_repeat).addWidget(self.text_repeat)
        self.stacked.addWidget(self.tab_repeat)

        # 独有歌曲
        self.tab_only = DualResultCard(left_label="歌单 A 独有", right_label="歌单 B 独有")
        self.stacked.addWidget(self.tab_only)

        # 同名不同歌手
        self.tab_suspect = DualResultCard(left_label="歌单 A 版本", right_label="歌单 B 版本")
        self.stacked.addWidget(self.tab_suspect)

        # 合并歌单
        self.tab_final = QWidget()
        self.text_final = QTextEdit()
        self.text_final.setReadOnly(True)
        self.text_final.setPlaceholderText("合并后的歌单（A独有 + B独有）")
        QVBoxLayout(self.tab_final).addWidget(self.text_final)
        self.stacked.addWidget(self.tab_final)

        layout.addWidget(self.stacked, 1)

        # ---- 底部导出栏 ----
        self.export_bar = ExportBar()
        layout.addWidget(self.export_bar)

    def _bind_signals(self):
        # Pivot 切换
        self.pivot.currentItemChanged.connect(self._on_pivot_changed)

        # 按钮信号（发射到外部，由 main_window.py 处理）
        self.btn_clear.clicked.connect(self.clear_signal)
        self.btn_start.clicked.connect(self._on_start_click)
        self.export_bar.export_clicked.connect(self.export_signal)

        # 页面内部：歌单卡片文本变化时更新状态显示
        self.card_a.text_modified.connect(lambda: self._update_card_status(self.card_a))
        self.card_b.text_modified.connect(lambda: self._update_card_status(self.card_b))

    def _on_pivot_changed(self, route_key: str):
        index_map = {
            "repeat": 0,
            "only": 1,
            "suspect": 2,
            "final": 3
        }
        idx = index_map.get(route_key, 0)
        self.stacked.setCurrentIndex(idx)

    def _on_start_click(self):
        # 原有判空逻辑保留（弹窗提示正常生效）
        a_text = self.card_a.get_text().strip()
        b_text = self.card_b.get_text().strip()
        if not self.file_a_path and not a_text:
            FeedbackHelper.show_error(self, "歌单A为空，请粘贴内容或导入文件！")
            return
        if not self.file_b_path and not b_text:
            FeedbackHelper.show_error(self, "歌单B为空，请粘贴内容或导入文件！")
            return
        mode = "strict" if self.radio_full.isChecked() else "name_only"
        # 修改：信号携带 path_a、path_b，不再让主窗口去读取自身不存在的属性
        self.start_compare_signal.emit(mode, self.file_a_path, self.file_b_path)

    def _update_card_status(self, card):
        text = card.get_text().strip()
        if text:
            line_count = len([line for line in text.splitlines() if line.strip()])
            card.set_status_text(f"(已加载 {line_count} 首)")
        else:
            card.set_status_text("(未加载)")

    # ---- 对外接口（供 main_window.py 调用填充结果） ----
    def set_result(self, result: dict):
        """填充对比结果到各个面板"""
        self.text_repeat.setPlainText(self._song_list_to_text(result.get("repeat", [])))
        self.tab_only.set_left_text(self._song_list_to_text(result.get("onlyA", [])))
        self.tab_only.set_right_text(self._song_list_to_text(result.get("onlyB", [])))
        self.tab_suspect.set_left_text(self._song_list_to_text(result.get("suspectA", [])))
        self.tab_suspect.set_right_text(self._song_list_to_text(result.get("suspectB", [])))
        self.text_final.setPlainText(self._song_list_to_text(result.get("final", [])))

    @staticmethod
    def _song_list_to_text(song_list: list) -> str:
        if not song_list:
            return ""
        lines = []
        for s in song_list:
            name = s.get("clean_name", s.get("raw_name", "未知"))
            singer = s.get("raw_singer", "")
            if singer:
                lines.append(f"{name} - {singer}")
            else:
                lines.append(name)
        return "\n".join(lines)



    # ---- 清空 ----
    def clear_all(self):
        self.card_a.clear()
        self.card_b.clear()
        self.text_repeat.clear()
        self.tab_only.clear_all()
        self.tab_suspect.clear_all()
        self.text_final.clear()
