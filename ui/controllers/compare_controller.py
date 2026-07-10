from PySide6.QtWidgets import QFileDialog, QWidget
from PySide6.QtCore import QObject

from ui.common.feedback_helper import FeedbackHelper
from ui.pages.compare_page import ComparePage
from core import export_songs_to_txt, compare_songs, parse_text, parse_excel
from core.utils.logger_config import get_logger

logger = get_logger(__name__)

# 歌单比对控制器 - 封装所有歌单比对相关的业务逻辑
class CompareController(QObject):
    """
    歌单比对控制器
    职责：处理歌单比对页面的所有业务逻辑
    包括：文件选择、对比执行、结果渲染、导出、清空
    """

    def __init__(self, page: ComparePage, parent_window: QWidget):
        super().__init__(parent_window)
        self.page = page
        self.parent = parent_window
        self.last_compare_result = None
        self._bind_signals()

    def _bind_signals(self):
        """绑定页面信号到控制器方法"""
        # 页面信号 → 控制器方法
        self.page.start_compare_signal.connect(self._on_compare)
        self.page.export_signal.connect(self._on_export)
        self.page.clear_signal.connect(self._on_clear)

        # 直接绑定按钮（文件选择）
        self.page.card_a.btn_import.clicked.connect(lambda: self._choose_file("A"))
        self.page.card_b.btn_import.clicked.connect(lambda: self._choose_file("B"))

    # ============================================================
    # 1. 文件选择
    # ============================================================
    def _choose_file(self, which: str):
        """选择歌单文件（A/B）"""
        path, _ = QFileDialog.getOpenFileName(
            self.parent, "选择歌单文件", "",
            "歌单文件 (*.txt *.xlsx *.xls *.csv);;所有文件 (*.*)"
        )
        if not path:
            return
        try:
            if path.lower().endswith((".xlsx", ".xls", ".csv")):
                if which == "A":
                    self.page.file_a_path = path
                    self.page.card_a.text_edit.setPlainText(f"[已导入表格文件]\n{path}")
                    self.page.card_a.status_label.setText("(已加载)")
                    self.page.card_a.status_label.setStyleSheet("color: #52c41a; font-size: 12px;")
                else:
                    self.page.file_b_path = path
                    self.page.card_b.text_edit.setPlainText(f"[已导入表格文件]\n{path}")
                    self.page.card_b.status_label.setText("(已加载)")
                    self.page.card_b.status_label.setStyleSheet("color: #52c41a; font-size: 12px;")
            else:
                with open(path, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read()
                if which == "A":
                    self.page.file_a_path = ""
                    self.page.card_a.text_edit.setPlainText(content)
                    self.page.card_a.status_label.setText("(已加载)")
                    self.page.card_a.status_label.setStyleSheet("color: #52c41a; font-size: 12px;")
                else:
                    self.page.file_b_path = ""
                    self.page.card_b.text_edit.setPlainText(content)
                    self.page.card_b.status_label.setText("(已加载)")
                    self.page.card_b.status_label.setStyleSheet("color: #52c41a; font-size: 12px;")
        except Exception as e:
            FeedbackHelper.show_error(self.parent, f"文件读取失败：{str(e)}")

    # ============================================================
    # 2. 执行对比
    # ============================================================
    def _on_compare(self, mode: str, path_a: str, path_b: str):
        """
        执行歌单对比
        参数由页面传递：mode, path_a, path_b
        """
        try:
            # 读取歌单A
            if path_a:
                with open(path_a, "rb") as f:
                    list_a, err = parse_excel(f.read(), path_a)
                if err:
                    FeedbackHelper.show_error(self.parent, f"解析失败：{err}")
                    return
            else:
                list_a = parse_text(self.page.card_a.text_edit.toPlainText())

            # 读取歌单B
            if path_b:
                with open(path_b, "rb") as f:
                    list_b, err = parse_excel(f.read(), path_b)
                if err:
                    FeedbackHelper.show_error(self.parent, f"解析失败：{err}")
                    return
            else:
                list_b = parse_text(self.page.card_b.text_edit.toPlainText())

            # 判空
            if not list_a and not list_b:
                FeedbackHelper.show_warn(self.parent, "请至少输入一份歌单！")
                return

            # 调用核心对比函数
            result = compare_songs(list_a, list_b, mode)
            self.last_compare_result = result

            # 渲染结果
            self._render_result(result)

            # 切换到第一个结果 Tab（完全重复歌曲）
            self.page.pivot.setCurrentItem("repeat")

            logger.info(f"歌单对比完成，A:{len(list_a)}首，B:{len(list_b)}首")
        except Exception as e:
            FeedbackHelper.show_error(self.parent, f"处理失败：{str(e)}")

    # ============================================================
    # 3. 渲染结果
    # ============================================================
    def _render_result(self, data: dict):
        """渲染对比结果到各个面板"""
        self.page.text_repeat.setPlainText(
            f"共 {len(data['repeat'])} 首\n\n{self._format_song_list(data['repeat'])}"
        )
        self.page.tab_only.left_text.setPlainText(
            f"共 {len(data['onlyA'])} 首\n\n{self._format_song_list(data['onlyA'])}"
        )
        self.page.tab_only.right_text.setPlainText(
            f"共 {len(data['onlyB'])} 首\n\n{self._format_song_list(data['onlyB'])}"
        )
        self.page.tab_suspect.left_text.setPlainText(
            f"共 {len(data['suspectA'])} 首\n\n{self._format_song_list(data['suspectA'])}"
        )
        self.page.tab_suspect.right_text.setPlainText(
            f"共 {len(data['suspectB'])} 首\n\n{self._format_song_list(data['suspectB'])}"
        )
        self.page.text_final.setPlainText(
            f"共 {len(data['final'])} 首无重复歌曲（A独有 + B独有）\n\n{self._format_song_list(data['final'])}"
        )

    @staticmethod
    def _format_song_list(song_list: list) -> str:
        """格式化歌曲列表为带序号的文本（静态工具方法）"""
        lines = []
        for idx, song in enumerate(song_list, 1):
            name = song.get('raw_name', song.get('name', '未知'))
            singer = song.get('raw_singer', song.get('singer', ''))
            lines.append(f"{idx}. {name} - {singer}")
        return "\n".join(lines)

    # ============================================================
    # 4. 导出
    # ============================================================
    def _on_export(self):
        """导出对比结果"""
        if not self.last_compare_result:
            FeedbackHelper.show_warn(self.parent, "请先执行对比操作！")
            return

        export_text = self.page.export_bar.combo_export.currentText()
        type_map = {
            "完全重复歌曲": "repeat",
            "歌单A独有歌曲": "onlyA",
            "歌单B独有歌曲": "onlyB",
            "合并歌单": "final",
            "同名歌曲不同歌手": "suspectA"
        }
        target_key = type_map.get(export_text, "repeat")
        song_list = self.last_compare_result.get(target_key, [])

        if not song_list:
            FeedbackHelper.show_warn(self.parent, "当前选择的内容为空，无法导出！")
            return

        default_name = f"{export_text}.txt"
        save_path, _ = QFileDialog.getSaveFileName(
            self.parent, "保存歌单", default_name, "文本文件 (*.txt)"
        )
        if not save_path:
            return

        try:
            count = export_songs_to_txt(song_list, save_path)
            FeedbackHelper.show_success(
                self.parent,
                f"已成功导出 {count} 首歌曲到：\n{save_path}"
            )
            logger.info(f"导出歌单成功：{save_path}，共 {count} 首")
        except Exception as e:
            FeedbackHelper.show_error(self.parent, f"导出失败：{str(e)}")

    # ============================================================
    # 5. 清空
    # ============================================================
    def _on_clear(self):
        """清空歌单比对页面（带确认弹窗）"""
        page = self.page

        # 判空：无内容直接提示，不弹确认框
        a_empty = (not page.file_a_path) and (not page.card_a.get_text().strip())
        b_empty = (not page.file_b_path) and (not page.card_b.get_text().strip())

        if a_empty and b_empty:
            FeedbackHelper.show_warn(self.parent, "当前无歌单数据，无需清空！")
            return

        # 二次确认
        confirm = FeedbackHelper.show_confirm(
            self.parent,
            "确认清空",
            "确定清空所有歌单文本与对比结果？操作无法撤销！"
        )
        if confirm:
            page.clear_all()
            page.file_a_path = ""
            page.file_b_path = ""
            self.last_compare_result = None
            logger.info("已清空歌单比对页面")
            FeedbackHelper.show_success(self.parent, "全部数据已清空")