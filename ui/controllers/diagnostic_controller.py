
import os
from PySide6.QtCore import QObject
from PySide6.QtWidgets import QWidget, QFileDialog, QApplication

from ui.common.feedback_helper import FeedbackHelper
from ui.pages.diagnostic_page import DiagnosticPage
from core.analysis.music_parser import parse_music_folder
from core.analysis.text_parser import parse_text_folder
from core.analysis.diagnostic_engine import (
    compare_music_and_text,
    export_diagnostic_report,
    export_diagnostic_markdown,
    export_text_parse_result
)
from core.utils.logger_config import get_logger

logger = get_logger(__name__)

# 匹配诊断控制器
class DiagnosticController(QObject):
    """匹配诊断控制器"""

    def __init__(self, page: DiagnosticPage, parent_window: QWidget):
        super().__init__(parent_window)
        self.page = page
        self.parent = parent_window

        self._diag_music_data = None
        self._diag_text_data = None
        self._diag_matched = []
        self._diag_unmatched = []

        self._bind_signals()

    def _bind_signals(self):
        """绑定页面信号到控制器方法"""
        self.page.music_folder_signal.connect(self._on_music_folder)
        self.page.text_folder_signal.connect(self._on_text_folder)
        self.page.compare_signal.connect(self._on_compare)
        self.page.export_csv_signal.connect(self._on_export_csv)
        self.page.export_md_signal.connect(self._on_export_md)
        self.page.export_text_result_signal.connect(self._on_export_text_result)
        self.page.export_only_changed_signal.connect(self._update_export_buttons)

    # ============================================================
    # 1. 选择文件夹
    # ============================================================

    def _on_music_folder(self):
        folder = QFileDialog.getExistingDirectory(self.parent, "选择音乐文件夹")
        if not folder:
            return
        self.page.label_music_status.setText(os.path.basename(folder))
        self.page.label_music_status.setStyleSheet("color: #52c41a;")
        data = parse_music_folder(folder)
        self._diag_music_data = data
        if data:
            preview = f"共 {len(data)} 首\n\n前三首示例：\n"
            for i, item in enumerate(data[:3], 1):
                preview += f"{i}. 文件名: {item['name']}\n"
                preview += f"   歌名+歌手: {item['name_song_singer']}\n"
                preview += f"   歌名: {item['song_name']}\n\n"
            self.page.text_music_preview.setPlainText(preview)
        else:
            self.page.text_music_preview.setPlainText("未扫描到音乐文件")
        self._update_compare_button()

    def _on_text_folder(self):
        folder = QFileDialog.getExistingDirectory(self.parent, "选择分类文本文件夹")
        if not folder:
            return
        self.page.label_text_status.setText(os.path.basename(folder))
        self.page.label_text_status.setStyleSheet("color: #52c41a;")
        data = parse_text_folder(folder)
        self._diag_text_data = data
        if data:
            preview = f"共 {len(data)} 首\n\n前三首示例：\n"
            for i, item in enumerate(data[:3], 1):
                preview += f"{i}. 文件名: {item['name']}\n"
                preview += f"   歌名+歌手: {item['name_song_singer']}\n"
                preview += f"   歌名: {item['song_name']}\n\n"
            self.page.text_text_preview.setPlainText(preview)
        else:
            self.page.text_text_preview.setPlainText("未解析到歌曲")
        self.page.btn_export_text_result.setEnabled(bool(data))
        self._update_compare_button()

    def _update_compare_button(self):
        has_music = bool(self._diag_music_data)
        has_text = bool(self._diag_text_data)
        self.page.btn_compare.setEnabled(has_music and has_text)
        if has_music and has_text:
            self.page.label_result_summary.setText(
                f"音乐 {len(self._diag_music_data)} 首，文本 {len(self._diag_text_data)} 首，准备就绪"
            )
            self.page.label_result_summary.setStyleSheet("color: #52c41a;")
        else:
            self.page.label_result_summary.setText("请先选择音乐文件夹和分类文本文件夹")
            self.page.label_result_summary.setStyleSheet("color: #888;")

    # ============================================================
    # 2. 执行比对
    # ============================================================

    def _on_compare(self):
        if not self._diag_music_data or not self._diag_text_data:
            return
        matched, unmatched = compare_music_and_text(self._diag_music_data, self._diag_text_data)
        self._diag_matched = matched
        self._diag_unmatched = unmatched
        self._render_result()
        self._update_export_buttons()

    def _render_result(self):
        result_text = ""
        if self._diag_matched:
            result_text += f"✅ 匹配 {len(self._diag_matched)} 首\n\n"
            level_counts = {}
            for item in self._diag_matched:
                level = item.get("match_level", "未知")
                level_counts[level] = level_counts.get(level, 0) + 1
            result_text += "匹配级别统计：\n"
            for level, count in sorted(level_counts.items()):
                result_text += f"  {level}: {count} 首\n"
        if self._diag_unmatched:
            result_text += f"\n❌ 不匹配 {len(self._diag_unmatched)} 首\n\n"
            for i, item in enumerate(self._diag_unmatched[:30], 1):
                result_text += f"{i}. {item['music_name']}\n"
                result_text += f"   音乐文件: 歌名+歌手={item['music_nss']}, 歌名={item['music_song']}\n"
                result_text += f"   匹配级别: {item['match_level']}\n\n"
            if len(self._diag_unmatched) > 30:
                result_text += f"... 还有 {len(self._diag_unmatched) - 30} 首"
        if not self._diag_matched and not self._diag_unmatched:
            result_text = "没有数据"
        self.page.text_result.setPlainText(result_text)

    def _update_export_buttons(self):
        export_only = self.page.check_export_only_unmatched.isChecked()
        if export_only:
            enable = bool(self._diag_unmatched)
        else:
            enable = bool(self._diag_matched) or bool(self._diag_unmatched)
        self.page.btn_export_csv.setEnabled(enable)
        self.page.btn_export_md.setEnabled(enable)

    # ============================================================
    # 3. 导出
    # ============================================================

    def _on_export_csv(self):
        if not self._diag_matched and not self._diag_unmatched:
            FeedbackHelper.show_warn(self.parent, "请先执行比对")
            return
        export_only = self.page.check_export_only_unmatched.isChecked()
        if export_only and not self._diag_unmatched:
            FeedbackHelper.show_warn(self.parent, "没有不匹配的歌曲需要导出")
            return
        path, _ = QFileDialog.getSaveFileName(
            self.parent, "保存诊断报告", "diagnostic_report.csv", "CSV文件 (*.csv)"
        )
        if path:
            try:
                export_diagnostic_report(
                    self._diag_matched, self._diag_unmatched, path, export_only
                )
                total = len(self._diag_unmatched) if export_only else (
                    len(self._diag_matched) + len(self._diag_unmatched)
                )
                FeedbackHelper.show_success(self.parent, f"已导出 {total} 条记录")
            except PermissionError:
                FeedbackHelper.show_error(self.parent, "文件被占用，请关闭文件后重试")
            except Exception as e:
                FeedbackHelper.show_error(self.parent, f"导出失败：{str(e)}")

    def _on_export_md(self):
        if not self._diag_matched and not self._diag_unmatched:
            FeedbackHelper.show_warn(self.parent, "请先执行比对")
            return
        export_only = self.page.check_export_only_unmatched.isChecked()
        if export_only and not self._diag_unmatched:
            FeedbackHelper.show_warn(self.parent, "没有不匹配的歌曲需要导出")
            return
        try:
            md = export_diagnostic_markdown(
                self._diag_matched, self._diag_unmatched, export_only
            )
            clipboard = QApplication.clipboard()
            clipboard.setText(md)
            FeedbackHelper.show_success(self.parent, "Markdown报告已复制到剪贴板")
        except Exception as e:
            FeedbackHelper.show_error(self.parent, f"复制失败：{str(e)}")

    def _on_export_text_result(self):
        if not self._diag_text_data:
            FeedbackHelper.show_warn(self.parent, "请先选择并解析分类文本文件夹")
            return
        path, _ = QFileDialog.getSaveFileName(
            self.parent, "保存解析结果", "text_parse_result.txt", "文本文件 (*.txt)"
        )
        if path:
            try:
                export_text_parse_result(self._diag_text_data, "", path)
                FeedbackHelper.show_success(self.parent, f"已导出到 {path}")
            except PermissionError:
                FeedbackHelper.show_error(self.parent, "文件被占用，请关闭文件后重试")
            except Exception as e:
                FeedbackHelper.show_error(self.parent, f"导出失败：{str(e)}")