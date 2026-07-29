# 分析导出控制器（管理三个Tab的所有业务逻辑）

from PySide6.QtCore import QObject
from PySide6.QtWidgets import QWidget, QFileDialog, QApplication

from ui.common.feedback_helper import FeedbackHelper
from ui.pages.analysis_page import AnalysisPage
from core.analysis.correct_loader import load_correct_songs_from_folder
from core.analysis.correct_management import (
    generate_from_folder, load_from_text_folder, load_from_csv,
    preview_correct_data, export_to_text, export_to_csv
)
from core.analysis.data_merger import merge_with_correct, get_wrong_type
from core.analysis.export_engine import export_to_markdown
from core.analysis.csv_importer import import_from_csv
from core.analysis.reclassify_engine import reclassify_from_data
from core.classify.classify_pipeline import ClassifyPipeline
# 正确分类管理专用（处理嵌套字典）
from core.analysis.correct_management import export_to_csv as cm_export_to_csv

# 数据导出专用（处理扁平列表）
from core.analysis.export_engine import export_to_csv
from core.utils.logger_config import get_logger
logger = get_logger(__name__)


class AnalysisController(QObject):
    """分析导出控制器"""

    def __init__(self, page: AnalysisPage, parent_window: QWidget, results: dict, correct_data: dict):
        """
        Args:
            page: AnalysisPage 实例
            parent_window: MainWindow 实例
            results: 分类结果字典（从 MainWindow 传入）
            correct_data: 正确分类数据（从 MainWindow 传入）
        """
        super().__init__(parent_window)
        self.page = page
        self.parent = parent_window
        self.results = results
        self.correct_data = correct_data

        self._cm_current_data = {}
        self._strategy_imported_data = []
        self._strategy_results = []
        self._analysis_data = []

        self._bind_signals()

    def _bind_signals(self):
        """绑定页面信号到控制器方法"""
        # Tab1：正确分类管理
        self.page.cm_browse_signal.connect(self._on_cm_browse)
        self.page.cm_export_text_signal.connect(self._on_cm_export_text)
        self.page.cm_export_csv_signal.connect(self._on_cm_export_csv)
        self.page.cm_set_correct_signal.connect(self._on_cm_set_correct)

        # Tab2：数据导出
        self.page.load_correct_signal.connect(self._on_load_correct)
        self.page.export_csv_signal.connect(self._on_export_csv)
        self.page.export_md_signal.connect(self._on_export_md)
        self.page.data_source_changed_signal.connect(self._on_data_source_changed)

        # Tab3：策略测试
        self.page.strategy_import_signal.connect(self._on_strategy_import)
        self.page.strategy_execute_signal.connect(self._on_strategy_execute)
        self.page.strategy_export_csv_signal.connect(self._on_strategy_export_csv)
        self.page.strategy_export_md_signal.connect(self._on_strategy_export_md)
        self.page.strategy_reset_signal.connect(self._on_strategy_reset)
        self.page.strategy_mode_changed_signal.connect(self._on_strategy_mode_changed)

    # ============================================================
    # Tab1：正确分类管理
    # ============================================================

    def _on_cm_browse(self):
        if self.page.radio_cm_folder.isChecked():
            folder = QFileDialog.getExistingDirectory(self.parent, "选择语种文件夹")
            if not folder:
                return
            self.page.set_cm_status(f"已选择: {folder}", True)
            data = generate_from_folder(folder)
            self._cm_current_data = data
            preview = preview_correct_data(data)
            self.page.set_cm_preview(preview)
            if any(data.values()):
                FeedbackHelper.show_success(self.parent, f"已生成 {sum(len(v) for v in data.values())} 首")
            else:
                FeedbackHelper.show_warn(self.parent, "未找到任何歌曲，请检查文件夹结构")

        elif self.page.radio_cm_text.isChecked():
            folder = QFileDialog.getExistingDirectory(self.parent, "选择语种文本文件夹")
            if not folder:
                return
            self.page.set_cm_status(f"已选择: {folder}", True)
            data = load_from_text_folder(folder)
            self._cm_current_data = data
            preview = preview_correct_data(data)
            self.page.set_cm_preview(preview)
            if any(data.values()):
                FeedbackHelper.show_success(self.parent, f"已加载 {sum(len(v) for v in data.values())} 首")
            else:
                FeedbackHelper.show_warn(self.parent, "未加载到任何歌曲，请检查文本文件格式")

        else:  # CSV
            path, _ = QFileDialog.getOpenFileName(self.parent, "选择正确分类数据表", "", "CSV文件 (*.csv)")
            if not path:
                return
            self.page.set_cm_status(f"已选择: {path}", True)
            data = load_from_csv(path)
            self._cm_current_data = data
            preview = preview_correct_data(data)
            self.page.set_cm_preview(preview)
            if any(data.values()):
                FeedbackHelper.show_success(self.parent, f"已加载 {sum(len(v) for v in data.values())} 首")
            else:
                FeedbackHelper.show_warn(self.parent, "CSV中未找到正确分类数据")

    def _on_cm_export_text(self):
        if not self._cm_current_data:
            FeedbackHelper.show_warn(self.parent, "请先生成或加载正确分类数据")
            return
        folder = QFileDialog.getExistingDirectory(self.parent, "选择导出文件夹")
        if not folder:
            return
        ok, msg = export_to_text(self._cm_current_data, folder)
        if ok:
            FeedbackHelper.show_success(self.parent, msg)
        else:
            FeedbackHelper.show_error(self.parent, msg)

    def _on_cm_export_csv(self):
        if not self._cm_current_data:
            FeedbackHelper.show_warn(self.parent, "请先生成或加载正确分类数据")
            return

        path, _ = QFileDialog.getSaveFileName(self.parent, "导出数据表", "correct_data.csv", "CSV文件 (*.csv)")
        if not path:
            return

        # ===== 使用 correct_management 的 export_to_csv（处理嵌套字典） =====
        ok, msg = cm_export_to_csv(self._cm_current_data, path)
        # =================================================================

        if ok:
            FeedbackHelper.show_success(self.parent, msg)
        else:
            if "被占用" in msg:
                FeedbackHelper.show_warn(self.parent, msg + "\n请关闭该文件后重试")
            else:
                FeedbackHelper.show_error(self.parent, msg)

    def _on_cm_set_correct(self):
        if not self._cm_current_data:
            FeedbackHelper.show_warn(self.parent, "请先生成或加载正确分类数据")
            return
        total = sum(len(v) for v in self._cm_current_data.values())
        if total == 0:
            FeedbackHelper.show_warn(self.parent, "当前正确分类数据为空，无法设置")
            return

        # 更新父窗口的 correct_data
        self.parent.correct_data = self._cm_current_data
        self.correct_data = self._cm_current_data
        self.page.set_load_status(f"已加载 {total} 首（来自正确分类管理）", True)

        # 更新加载详情
        detail = "=== 加载详情 ===\n\n来源：正确分类管理\n\n"
        lang_names = {"chinese": "中文", "japanese": "日语", "korean": "韩语",
                      "english": "英语", "instrumental": "纯音乐", "other": "其他", "unknown": "未分类"}
        for lang, songs in self.correct_data.items():
            if songs:
                detail += f"  {lang_names.get(lang, lang)}：{len(songs)} 首\n"
        detail += f"\n合计：{total} 首"
        self.page.set_load_detail(detail)

        FeedbackHelper.show_success(self.parent, f"已设为当前正确分类，共 {total} 首")
        self._update_analysis_preview()

    # ============================================================
    # Tab2：数据导出
    # ============================================================

    def _on_load_correct(self):
        folder = QFileDialog.getExistingDirectory(self.parent, "选择分类文本文件夹")
        if not folder:
            return

        data = load_correct_songs_from_folder(folder)
        self.correct_data = data
        self.parent.correct_data = data

        total = sum(len(v) for v in data.values())
        self.page.set_load_status(f"已加载 {total} 首", True)

        detail = "=== 加载详情 ===\n\n"
        detail += f"文件夹：{folder}\n\n"
        lang_names = {"chinese": "中文", "japanese": "日语", "korean": "韩语",
                      "english": "英语", "instrumental": "纯音乐", "other": "其他", "unknown": "未分类"}
        for lang, songs in data.items():
            if songs:
                detail += f"  {lang_names.get(lang, lang)}：{len(songs)} 首\n"
        detail += f"\n合计：{total} 首"
        self.page.set_load_detail(detail)

        self._update_analysis_preview()

    def _on_export_csv(self):
        self._export_analysis("csv")

    def _on_export_md(self):
        self._export_analysis("md")

    def _export_analysis(self, format_type: str):
        if not self._analysis_data:
            FeedbackHelper.show_warn(self.parent, "请先执行分类并加载正确分类文本")
            return

        if format_type == "csv":
            path, _ = QFileDialog.getSaveFileName(self.parent, "保存CSV", "analysis_result.csv", "CSV文件 (*.csv)")
            if not path:
                return
            try:
                export_to_csv(self._analysis_data, path)
                FeedbackHelper.show_success(self.parent, f"已导出 {len(self._analysis_data)} 行数据")
            except PermissionError:
                FeedbackHelper.show_warn(self.parent, "文件被占用，请关闭后重试")
            except Exception as e:
                FeedbackHelper.show_error(self.parent, f"导出失败：{str(e)}")
        else:  # md
            try:
                md_text = export_to_markdown(self._analysis_data)
                clipboard = QApplication.clipboard()
                clipboard.setText(md_text)
                FeedbackHelper.show_success(self.parent, "Markdown表格已复制到剪贴板")
            except Exception as e:
                FeedbackHelper.show_error(self.parent, f"复制失败：{str(e)}")

    def _on_data_source_changed(self):
        self._update_analysis_preview()

    def _get_current_classify_result(self):
        source = self.page.get_data_source()
        if source == "合并(模式3+4)":
            if 'mode3' in self.results and 'mode4' in self.results:
                return ClassifyPipeline.merge_results(self.results['mode3'], self.results['mode4'])
            return {}
        elif source == "模式4（复核）":
            return self.results.get('mode4', {})
        else:
            return self.results.get('mode3', {})

    def _update_analysis_preview(self):
        classify_result = self._get_current_classify_result()
        if not classify_result:
            self.page.set_analysis_preview("请先执行分类（模式3或模式4）")
            return

        if not self.correct_data or sum(len(v) for v in self.correct_data.values()) == 0:
            self.page.set_analysis_preview("请先点击「加载正确分类文本」按钮加载分类文本")
            return

        merged = merge_with_correct(classify_result, self.correct_data)
        all_data = merged.get("all", [])
        if not all_data:
            self.page.set_analysis_preview(
                "⚠️ 合并结果为空，可能原因：\n"
                "1. 分类结果和正确分类文本中的歌曲名格式不一致，无法匹配\n"
                "2. 请检查分类结果中的歌曲名和正确分类文本中的歌曲名是否对应"
            )
            return

        self._analysis_data = all_data
        wrong_list = merged.get("wrong", [])
        unmatched_list = merged.get("unmatched", [])
        correct_list = merged.get("correct", [])
        total = len(all_data)

        preview = f"=== 汇总 ===\n"
        preview += f"总歌曲：{total} 首\n"
        preview += f"正确：{len(correct_list)} 首\n"
        preview += f"误判：{len(wrong_list)} 首\n"
        preview += f"未匹配：{len(unmatched_list)} 首\n"
        preview += f"准确率：{len(correct_list) / (len(correct_list) + len(wrong_list)) * 100:.2f}%（已匹配歌曲）\n\n"

        if wrong_list:
            preview += f"=== 误判歌曲（{len(wrong_list)} 首）===\n\n"
            for idx, item in enumerate(wrong_list[:30], 1):
                preview += f"{idx}. {item.get('name', '未知')}\n"
                preview += f"   分类：{item.get('classify_lang')} → 正确：{item.get('correct_lang')}\n"
            if len(wrong_list) > 30:
                preview += f"\n... 还有 {len(wrong_list) - 30} 首"

        if unmatched_list:
            preview += f"\n\n=== 未匹配歌曲（{len(unmatched_list)} 首）===\n\n"
            for idx, item in enumerate(unmatched_list[:30], 1):
                preview += f"{idx}. {item.get('name', '未知')}\n"
                preview += f"   分类：{item.get('classify_lang')} → 正确：未匹配\n"
            if len(unmatched_list) > 30:
                preview += f"\n... 还有 {len(unmatched_list) - 30} 首"

        if not wrong_list and not unmatched_list:
            preview += "🎉 所有歌曲分类正确！"

        self.page.set_analysis_preview(preview)

    # ============================================================
    # Tab3：策略测试
    # ============================================================

    def _on_strategy_import(self):
        path, _ = QFileDialog.getOpenFileName(self.parent, "导入数据表", "", "CSV文件 (*.csv)")
        if not path:
            return

        try:
            data = import_from_csv(path)
            self._strategy_imported_data = data
            total = len(data)

            # ---- 统计正确、误判、未匹配 ----
            correct_list = []
            wrong_list = []
            unmatched_list = []

            for d in data:
                correct_lang = d.get("correct_lang", "unknown")
                classify_lang = d.get("classify_lang", "unknown")

                if correct_lang == "unknown":
                    unmatched_list.append(d)
                elif classify_lang == correct_lang:
                    correct_list.append(d)
                else:
                    wrong_list.append(d)

            correct_count = len(correct_list)
            wrong_count = len(wrong_list)
            unmatched_count = len(unmatched_list)
            total_matched = correct_count + wrong_count
            accuracy = correct_count / total_matched * 100 if total_matched > 0 else 0
            # ---------------------------------

            self.page.set_strategy_import_status(f"已导入 {total} 首", True)

            # ---- 显示统计信息（包含未匹配） ----
            info = f"总歌曲：{total} 首\n"
            info += f"正确：{correct_count} 首\n"
            info += f"误判：{wrong_count} 首\n"
            info += f"未匹配：{unmatched_count} 首\n"
            info += f"准确率：{accuracy:.2f}%（已匹配歌曲）\n"
            # ---------------------------------

            # 窗口数检测
            if data:
                wc_counts = {}
                for d in data:
                    wc = d.get("window_count", 0)
                    wc_counts[wc] = wc_counts.get(wc, 0) + 1
                major_wc = max(wc_counts.items(), key=lambda x: x[1])
                major_ratio = major_wc[1] / total

                info += f"\n窗口数分布：{wc_counts}\n"
                info += f"主要窗口数：{major_wc[0]}（占比 {major_ratio:.1%}）\n"

                if major_wc[0] == 5:
                    self.page.set_current_windows(f"{major_wc[0]}（模式3数据表）")
                elif major_wc[0] == 8:
                    self.page.set_current_windows(f"{major_wc[0]}（模式4数据表）")
                else:
                    self.page.set_current_windows(f"{major_wc[0]}（混合模式）")

                if major_ratio >= 0.8 and major_wc[0] in (5, 8):
                    mode = "模式3（严格）" if major_wc[0] == 5 else "模式4（复核）"
                    info += f"建议执行：{mode}\n"
                    idx = self.page.combo_strategy_mode.findText(mode)
                    if idx >= 0:
                        self.page.combo_strategy_mode.setCurrentIndex(idx)
                else:
                    info += "数据表为混合模式，建议分别导入模式3或模式4数据表\n"

            self.page.set_strategy_info(info)
            self.page.set_strategy_execute_enabled(True)
            self.page.set_strategy_result_summary("数据已导入，点击执行判定", True)

        except Exception as e:
            FeedbackHelper.show_error(self.parent, f"导入失败：{str(e)}")

    def _on_strategy_execute(self):
        if not self._strategy_imported_data:
            FeedbackHelper.show_warn(self.parent, "请先导入数据表")
            return

        mode_text = self.page.get_strategy_mode()
        mode = "mode3" if "模式3" in mode_text else "mode4"

        sample = self._strategy_imported_data[0] if self._strategy_imported_data else {}
        window_count = sample.get("window_count", 0)
        if (mode == "mode3" and window_count >= 8) or (mode == "mode4" and window_count <= 5):
            reply = FeedbackHelper.show_confirm(
                self.parent,
                "窗口数不匹配提示",
                f"当前数据表窗口数为 {window_count}，{mode_text}通常使用{'5' if mode == 'mode3' else '8'}窗口数据表。\n执行结果可能不准确，是否继续？"
            )
            if not reply:
                return

        params = self.page.get_strategy_params()
        try:
            results = reclassify_from_data(self._strategy_imported_data, mode, params)
            self._strategy_results = results

            total = len(results)
            correct_list = []
            wrong_list = []
            unmatched_list = []

            for r in results:
                reclassify_lang = r.get("reclassify_lang", "unknown")
                correct_lang = r.get("correct_lang", "unknown")

                if correct_lang == "unknown":
                    unmatched_list.append(r)
                elif reclassify_lang == correct_lang:
                    correct_list.append(r)
                else:
                    wrong_list.append(r)

            result_text = f"=== 执行结果 ===\n"
            result_text += f"模式：{mode_text}\n"
            result_text += f"总歌曲：{total} 首\n"
            result_text += f"正确：{len(correct_list)} 首\n"
            result_text += f"误判：{len(wrong_list)} 首\n"
            result_text += f"未匹配：{len(unmatched_list)} 首\n"
            result_text += f"准确率：{len(correct_list) / (len(correct_list) + len(wrong_list)) * 100:.2f}%（已匹配歌曲）\n\n"

            if wrong_list:
                result_text += "=== 误判歌曲 ===\n\n"
                displayed = 0
                for r in wrong_list:
                    displayed += 1
                    if displayed > 30:
                        break
                    result_text += f"{displayed}. {r.get('name', '未知')}\n"
                    result_text += f"   判定：{r.get('reclassify_lang', 'unknown')} → 正确：{r.get('correct_lang', 'unknown')}\n"
                    step = r.get('reclassify_trigger_step', '')
                    result_text += f"   触发步骤：{step if step else '（未记录）'}\n\n"
                if len(wrong_list) > 30:
                    result_text += f"\n... 还有 {len(wrong_list) - 30} 首"

            if unmatched_list:
                result_text += f"\n=== 未匹配歌曲 ===\n\n"
                for idx, r in enumerate(unmatched_list[:30], 1):
                    result_text += f"{idx}. {r.get('name', '未知')}\n"
                    result_text += f"   判定：{r.get('reclassify_lang', 'unknown')} → 正确：未匹配\n"
                if len(unmatched_list) > 30:
                    result_text += f"\n... 还有 {len(unmatched_list) - 30} 首"

            self.page.set_strategy_result(result_text)
            total_matched = len(correct_list) + len(wrong_list)
            if total_matched > 0:
                acc = len(correct_list) / total_matched * 100
                self.page.set_strategy_result_summary(f"执行完成：准确率 {acc:.2f}%", len(wrong_list) == 0)
            else:
                self.page.set_strategy_result_summary("执行完成：无已匹配歌曲", False)
            self.page.set_strategy_export_enabled(True)

        except Exception as e:
            FeedbackHelper.show_error(self.parent, f"执行失败：{str(e)}")

    def _on_strategy_export_csv(self):
        if not self._strategy_results:
            FeedbackHelper.show_warn(self.parent, "请先执行判定")
            return

        path, _ = QFileDialog.getSaveFileName(self.parent, "保存策略测试结果", "strategy_result.csv", "CSV文件 (*.csv)")
        if not path:
            return

        export_data = []
        for r in self._strategy_results:
            item = r.copy()
            item["classify_lang"] = item.get("reclassify_lang", "unknown")
            item["trigger_step"] = item.get("reclassify_trigger_step", "")
            correct_lang = item.get("correct_lang", "unknown")
            classify_lang = item.get("classify_lang", "unknown")
            item["is_wrong"] = (correct_lang != "unknown" and classify_lang != correct_lang)
            item["wrong_type"] = get_wrong_type(classify_lang, correct_lang) if item["is_wrong"] else "正确"
            export_data.append(item)

        try:
            export_to_csv(export_data, path)
            FeedbackHelper.show_success(self.parent, f"已导出 {len(export_data)} 条数据")
        except PermissionError:
            FeedbackHelper.show_warn(self.parent, "文件被占用，请关闭后重试")
        except Exception as e:
            FeedbackHelper.show_error(self.parent, f"导出失败：{str(e)}")

    def _on_strategy_export_md(self):
        if not self._strategy_results:
            FeedbackHelper.show_warn(self.parent, "请先执行判定")
            return

        try:
            export_data = []
            for r in self._strategy_results:
                item = r.copy()
                item["classify_lang"] = item.get("reclassify_lang", "")
                item["trigger_step"] = item.get("reclassify_trigger_step", "")
                export_data.append(item)
            md_text = export_to_markdown(export_data)
            clipboard = QApplication.clipboard()
            clipboard.setText(md_text)
            FeedbackHelper.show_success(self.parent, "Markdown表格已复制到剪贴板")
        except Exception as e:
            FeedbackHelper.show_error(self.parent, f"复制失败：{str(e)}")

    def _on_strategy_reset(self):
        """恢复默认配置：从 config.yaml 读取参数并应用到 UI"""
        self.page.reset_strategy_params()  # ← 调用页面的重置方法
        FeedbackHelper.show_success(self.parent, "已恢复为配置文件中的默认参数")

    def _on_strategy_mode_changed(self):
        # 策略模式切换时的处理
        pass

    def update_data_source_combo(self):
        """更新数据源下拉框的可用状态"""
        has_mode3 = 'mode3' in self.results
        has_mode4 = 'mode4' in self.results
        # 单独模式下，只有模式3和模式4可用时启用对应选项
        # 简化处理：如果有结果就启用
        for i in range(self.page.combo_data_source.count()):
            text = self.page.combo_data_source.itemText(i)
            if text == "模式3（严格）":
                self.page.combo_data_source.model().item(i).setEnabled(has_mode3)
            elif text == "模式4（复核）":
                self.page.combo_data_source.model().item(i).setEnabled(has_mode4)
            elif text == "合并(模式3+4)":
                self.page.combo_data_source.model().item(i).setEnabled(has_mode3 and has_mode4)