import os
import time
import shutil
from PySide6.QtCore import QObject, QThread, Signal, QMutex, QMutexLocker
from PySide6.QtWidgets import QWidget, QFileDialog

from ui.common.feedback_helper import FeedbackHelper
from ui.pages.classify_page import ClassifyPage
from core.classify.classify_pipeline import ClassifyPipeline, ClassifyMode
from core.utils.file_utils import get_music_files
from core.download.model_downloader import ModelDownloadManager
from ui.widgets.model_download_dialog import ModelDownloadDialog
from ui.widgets.model_loading_dialog import ModelLoadingDialog
from typing import Optional

from core.utils.logger_config import get_logger
logger = get_logger(__name__)


# ---- Worker 线程 ----
class ClassifyWorker(QThread):
    progress_signal = Signal(int, str)
    finished_signal = Signal(dict)
    error_signal = Signal(str)

    def __init__(self, file_list, mode, model_name="small", device="auto"):
        super().__init__()
        self.file_list = file_list
        self.mode = mode
        self.model_name = model_name
        self.device = device
        self._is_stop = False
        self.lock = QMutex()
        self.pipeline = None

    def stop_task(self):
        with QMutexLocker(self.lock):
            self._is_stop = True
        if self.pipeline:
            self.pipeline.cancel()

    def run(self):
        try:
            self.pipeline = ClassifyPipeline(self.mode, model_name=self.model_name, device=self.device)

            def progress_cb(percent, msg):
                with QMutexLocker(self.lock):
                    if self._is_stop:
                        return
                self.progress_signal.emit(percent, msg)

            result = self.pipeline.classify_files(self.file_list, progress_cb)
            if not self._is_stop:
                self.finished_signal.emit(result)
            else:
                self.finished_signal.emit({})
        except Exception as e:
            # ---- 如果是取消导致的异常，不报错 ----
            if self._is_stop:
                self.finished_signal.emit({})
                return
            # --------------------------------
            if not self._is_stop:
                self.error_signal.emit(str(e))
        finally:
            try:
                if self.pipeline:
                    self.pipeline._cleanup_audio_resources()
                    self.pipeline = None
            except Exception as e:
                logger.debug(f"清理资源时出现异常（可忽略）: {e}")

class EnhancedWorker(QThread):
    progress_signal = Signal(int, str)
    finished_signal = Signal(dict)
    error_signal = Signal(str)

    def __init__(self, pipeline, file_list, is_independent=False):
        super().__init__()
        self.pipeline = pipeline
        self.file_list = file_list
        self.is_independent = is_independent
        self._is_stop = False
        self.lock = QMutex()

    def stop_task(self):
        with QMutexLocker(self.lock):
            self._is_stop = True
        if self.pipeline:
            self.pipeline.cancel()

    def run(self):
        import torch
        if torch.cuda.is_available():
            torch.cuda.synchronize()
        try:
            self.progress_signal.emit(0, "正在加载模型进行复核...")

            def progress_cb(percent, msg):
                with QMutexLocker(self.lock):
                    if self._is_stop:
                        return
                self.progress_signal.emit(percent, msg)

            result = self.pipeline.reclassify_instrumental(
                self.file_list, progress_cb, is_independent=self.is_independent
            )
            if not self._is_stop:
                self.finished_signal.emit(result)
            else:
                self.finished_signal.emit({})
        except Exception as e:
            if not self._is_stop:
                self.error_signal.emit(str(e))
        finally:
            # ---- 只释放 pipeline 引用，不重复清理 ----
            try:
                if self.pipeline:
                    # pipeline 自己会在内部清理
                    self.pipeline = None
            except Exception as e:
                logger.debug(f"释放 pipeline 引用时出现异常（可忽略）: {e}")


# ---- 控制器 ----
class ClassifyDirectController(QObject):
    """直接分类控制器"""

    def __init__(self, page: ClassifyPage, parent_window: QWidget, results: dict):
        super().__init__(parent_window)
        self.page = page
        self.parent = parent_window
        self.results = results

        self._model_loaded_notified = False  # 是否已通知模型加载成功

        # ---- 模型下载状态 ----
        self._downloading_model = None
        self._pending_model = None
        self._cuda_available = None  # 缓存 CUDA 状态

        self.current_worker: Optional[QThread] = None
        self.current_mode_key = None
        self.is_task_running = False
        self.enhanced_start_time = None
        self.is_independent_mode4 = False
        self.music_files = []
        self.classify_worker = None
        self.enhanced_worker = None

        self._bind_signals()

        # ===== 新增：初始化设备提示 =====
        self._update_device_hint()
        # ===============================
        # ---- 新增：连接下载管理器信号（只连接一次） ----
        manager = ModelDownloadManager.instance()
        manager.finished.connect(self._on_download_finished)
        manager.error.connect(self._on_download_error)

    def _bind_signals(self):
        """绑定页面信号到控制器方法"""
        self.page.direct_dir_signal.connect(self._choose_music_dir)
        self.page.direct_start_signal.connect(self._start_classify)
        self.page.direct_cancel_signal.connect(self._cancel_classify)
        self.page.direct_export_signal.connect(self._export_classify)
        self.page.direct_enhanced_signal.connect(self._run_enhanced)
        self.page.direct_enhanced_folder_signal.connect(self._browse_enhanced_folder)
        self.page.direct_result_mode_changed_signal.connect(self._on_result_mode_changed)
        self.page.direct_enhanced_limit_changed_signal.connect(self._update_enhanced_button_state)
        self.page.direct_device_changed_signal.connect(self._on_device_changed)
        self.page.direct_export_browse_signal.connect(self._browse_export_location)
        self.page.direct_open_export_folder_signal.connect(self._open_export_folder)
        self.page.direct_check_changed_signal.connect(self._on_check_changed)

    # ============================================================
    # 1. 文件夹选择
    # ============================================================
    def _choose_music_dir(self):
        dir_path = QFileDialog.getExistingDirectory(self.parent, "选择音乐文件夹")
        if dir_path:
            self.page.edit_dir.setText(dir_path)

    def _on_device_changed(self, device_text: str):
        """设备切换时更新提示"""
        self._update_device_hint()

    def _update_device_hint(self):
        if self._cuda_available is None:
            import torch
            self._cuda_available = torch.cuda.is_available()
        if self._cuda_available:
            self.page.label_device_hint.setText("检测到 NVIDIA GPU，推荐使用 GPU 加速。")
        else:
            self.page.label_device_hint.setText("未检测到 NVIDIA GPU，将使用 CPU 运算（速度较慢）。")

    # ============================================================
    # 开始分类（含模型检测）
    # ============================================================
    def _start_classify(self):
        dir_path = self.page.edit_dir.text()
        if not os.path.isdir(dir_path):
            FeedbackHelper.show_warn(self.parent, "请选择有效文件夹")
            return

        if self.page.radio_mode_fast.isChecked():
            self._do_classify(ClassifyMode.FAST)
            return

        model_text = self.page.combo_model.currentText()
        model_name = "small" if "small" in model_text.lower() else "base"

        manager = ModelDownloadManager.instance()
        if manager.check_model_exists(model_name):
            self._show_loading_and_classify(model_name)
            return

        # ---- 修改：记录待下载模型 ----
        self._pending_model = model_name
        self._show_download_dialog(model_name)

    def _show_download_dialog(self, model_name: str):
        """显示模型下载弹窗（信号已在 __init__ 中连接）"""
        dialog = ModelDownloadDialog(model_name, self.parent)
        dialog.exec()

    def _on_download_finished(self, name: str, file_path: str):
        """下载完成回调（由管理器信号触发）"""
        if self._pending_model and name == self._pending_model:
            self._show_loading_and_classify(name)
            self._pending_model = None

    def _on_download_error(self, name: str, error_msg: str):
        """下载失败回调"""
        if self._pending_model and name == self._pending_model:
            logger.warning(f"模型 {name} 下载失败: {error_msg}")
            self._pending_model = None

    def _show_loading_and_classify(self, model_name: str):
        loading_dialog = ModelLoadingDialog(model_name, self.parent)
        loading_dialog.show()
        from PySide6.QtCore import QTimer
        def start_classify():
            loading_dialog.accept()
            self._do_classify(
                ClassifyMode.STANDARD if not self.page.radio_mode_strict.isChecked() else ClassifyMode.STRICT
            )
        QTimer.singleShot(500, start_classify)

    # ============================================================
    # 执行分类（原 _start_classify 的主体逻辑）
    # ============================================================
    def _do_classify(self, mode):
        """执行分类（原 _start_classify 中的分类逻辑）"""
        self.current_worker = None
        dir_path = self.page.edit_dir.text()

        if mode == ClassifyMode.FAST:
            self.current_mode_key = 'mode1'
        elif mode == ClassifyMode.STANDARD:
            self.current_mode_key = 'mode2'
        else:
            self.current_mode_key = 'mode3'

        # 检查依赖（非快速模式）
        test_pipe = None
        if mode != ClassifyMode.FAST:
            test_pipe = ClassifyPipeline()
            if not test_pipe.deps_ok:
                FeedbackHelper.show_info(
                    self.parent,
                    f"{test_pipe.dep_msg}\n\n程序将自动切换为【快速模式】"
                )
                mode = ClassifyMode.FAST
                self.page.radio_mode_fast.setChecked(True)
                self.current_mode_key = 'mode1'
        # ---- 清理测试用 pipeline ----
        if test_pipe:
            test_pipe._cleanup_audio_resources()
            test_pipe = None

        self.music_files = get_music_files(dir_path)
        if not self.music_files:
            FeedbackHelper.show_warn(self.parent, "未扫描到音频文件")
            return

        if mode == ClassifyMode.STRICT:
            reply = FeedbackHelper.show_confirm(
                self.parent,
                "严格模式提示",
                "严格模式将对所有音频文件进行完整识别，每个文件可能需要数秒至数十秒，是否继续？"
            )
            if not reply:
                return

        # ---- 禁用按钮 ----
        self.page.set_direct_buttons(False, True)
        self.page.classify_progress_bar.setValue(0)
        self.is_task_running = True
        self.page.btn_enhanced.setEnabled(False)

        # ---- 读取模型和设备选择 ----
        model_text = self.page.combo_model.currentText()
        model_name = "small" if "small" in model_text.lower() else "base"
        device_text = self.page.combo_device.currentText()
        if "自动" in device_text:
            device = "auto"
        elif "GPU" in device_text:
            device = "cuda"
        else:
            device = "cpu"

        # ---- 创建 Worker 并启动 ----
        self.current_worker = ClassifyWorker(self.music_files, mode, model_name=model_name, device=device)
        self.current_worker.progress_signal.connect(self._update_classify_progress)
        self.current_worker.finished_signal.connect(self._on_classify_finished)
        self.current_worker.error_signal.connect(self._on_classify_error)
        self.current_worker.start()
        logger.info(f"分类线程启动，模式：{mode.value}，模型：{model_name}，设备：{device}")

    def _update_classify_progress(self, percent: int, msg: str):
        # 更新进度条（原有逻辑）
        self.page.set_direct_progress(percent, msg)

        # ---- 新增：模型加载成功通知 ----
        if not self._model_loaded_notified and percent > 0:
            # ---- 根据 current_mode_key 决定显示名称 ----
            mode_display_map = {
                'mode1': '快速模式',
                'mode2': '标准模式',
                'mode3': '严格模式',
                'mode4': '复核模式',
            }
            mode_display = mode_display_map.get(self.current_mode_key, "标准模式")
            # ------------------------------------------------

            FeedbackHelper.show_success(
                self.parent,
                f"模型加载成功，开始执行 {mode_display}"
            )
            self._model_loaded_notified = True

    def _on_classify_finished(self, result):
        # ---- 检查是否已被取消 ----
        if not self.is_task_running:
            logger.debug("_on_classify_finished: 任务已取消，忽略结果")
            return
        # --------------------------------
        self.is_task_running = False
        self.page.set_direct_buttons(True, False)

        if not result:
            if self.current_mode_key:
                logger.info(f"{self.current_mode_key} 分类被取消")
            self._update_enhanced_button_state()
            self.current_worker = None
            return

        self.results[self.current_mode_key] = result
        self._update_mode_combos()

        mode_text_map = {"mode1": "模式1（快速）", "mode2": "模式2（标准）", "mode3": "模式3（严格）"}
        text = mode_text_map.get(self.current_mode_key, "")
        if text:
            self.page.set_result_mode(text)
            self.page.set_export_mode(text)

        self._display_result(result)
        self.page.classify_progress_bar.setValue(100)
        self._update_enhanced_button_state()

        mode_display_map = {"mode1": "快速模式", "mode2": "标准模式", "mode3": "严格模式", "mode4": "复核模式"}
        mode_name = mode_display_map.get(self.current_mode_key, self.current_mode_key)
        FeedbackHelper.show_success(self.parent, f"{mode_name} 分类完成")

        self.current_worker = None

        # 刷新分析导出预览（由主窗口提供方法）
        if hasattr(self.parent, '_update_analysis_preview'):
            self.parent._update_analysis_preview()

    def _on_classify_error(self, err_msg):
        self.is_task_running = False
        self.page.set_direct_buttons(True, False)
        self.page.classify_progress_bar.setValue(0)
        self._update_enhanced_button_state()
        FeedbackHelper.show_error(self.parent, f"分类失败：{err_msg}")

    def _cancel_classify(self):
        worker = self.current_worker
        if worker and worker.isRunning():
            # 1. 停止任务
            worker.stop_task()
            self.page.btn_cancel_classify.setEnabled(False)

            # 2. 进度条显示"正在取消..."（使用现有的 setProgress 方法）
            self.page.classify_progress_bar.setProgress(0, "正在取消...")
            # 可选：进度条文字也显示"正在取消..."
            self.page.classify_progress_bar.setFormat("正在取消...")

            # 3. 等待线程结束（15秒）
            if not worker.wait(15000):
                logger.warning("取消超时（15秒），线程可能仍在执行")
                worker.wait(5000)

            # 4. 断开信号连接
            try:
                worker.progress_signal.disconnect()
                worker.finished_signal.disconnect()
                worker.error_signal.disconnect()
            except:
                pass

            # 5. 清理 GPU 资源
            try:
                import torch
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
                    torch.cuda.synchronize()
            except:
                pass

            # 6. 释放 Worker
            worker.deleteLater()
            self.current_worker = None
            self.is_task_running = False

            # 7. 恢复进度条
            self.page.classify_progress_bar.setFormat("%p%")
            self.page.classify_progress_bar.reset()
            self.page.btn_classify.setEnabled(True)
            self.page.btn_enhanced.setEnabled(True)
            self._update_enhanced_button_state()

            FeedbackHelper.show_warn(self.parent, "已取消分类任务")
        else:
            logger.info("没有正在运行的任务可以取消")

    # ============================================================
    # 3. 结果展示
    # ============================================================
    def _mode_text_to_key(self, text):
        mapping = {
            "模式1（快速）": "mode1",
            "模式2（标准）": "mode2",
            "模式3（严格）": "mode3",
            "模式4（复核）": "mode4",
            "合并(模式3+4)": "merged",
            "独立文件夹(模式4)": "independent_mode4"
        }
        return mapping.get(text, "")

    def _update_mode_combos(self):
        """
        更新结果模式和导出模式下拉框
        规则：
        - 全部未执行 → 整个下拉框禁用，选项为空
        - 执行了哪个模式 → 仅显示对应的选项
        - 执行了模式3+模式4 → 额外显示"合并(模式3+4)"
        - 独立文件夹模式4 单独处理，不参与合并
        """
        all_modes = [
            "模式1（快速）",
            "模式2（标准）",
            "模式3（严格）",
            "模式4（复核）",
            "合并(模式3+4)",
            "独立文件夹(模式4)"
        ]

        # ---- 判断哪些模式已执行 ----
        has_mode1 = 'mode1' in self.results
        has_mode2 = 'mode2' in self.results
        has_mode3 = 'mode3' in self.results
        has_mode4 = 'mode4' in self.results  # 依赖模式4
        has_independent_mode4 = 'independent_mode4' in self.results
        has_merged = has_mode3 and has_mode4  # 合并需要模式3+依赖模式4

        # ---- 收集可用的模式 ----
        available = []
        if has_mode1:
            available.append("模式1（快速）")
        if has_mode2:
            available.append("模式2（标准）")
        if has_mode3:
            available.append("模式3（严格）")
        if has_mode4:
            available.append("模式4（复核）")
        if has_merged:
            available.append("合并(模式3+4)")
        if has_independent_mode4:
            available.append("独立文件夹(模式4)")

        # ---- 更新下拉框 ----
        self.page.update_result_mode_items(available)
        self.page.update_export_mode_items(available)

        # ---- 如果有可用模式，自动选中第一个（即为默认） ----
        if available:
            # 按优先级重新排序（让模式3优先于模式1）
            priority = [
                "模式3（严格）",
                "模式4（复核）",
                "合并(模式3+4)",
                "独立文件夹(模式4)",
                "模式1（快速）",
                "模式2（标准）"
            ]
            # 在 priority 中查找第一个在 available 中的模式
            for mode_text in priority:
                if mode_text in available:
                    # 下拉框已在添加时默认选中第一个（即按 available 顺序）
                    # 但为了确保选中的是优先级最高的，重新设置
                    idx = self.page.combo_result_mode.findText(mode_text)
                    if idx >= 0:
                        self.page.combo_result_mode.setCurrentIndex(idx)
                        # 同步导出模式下拉框
                        idx2 = self.page.combo_export_mode.findText(mode_text)
                        if idx2 >= 0:
                            self.page.combo_export_mode.setCurrentIndex(idx2)
                    break

    def _display_result(self, result):
        if not result:
            self._clear_result_display()
            return
        self.page.set_lang_text("cn", self._format_file_list(result.get('chinese', [])))
        self.page.set_lang_text("en", self._format_file_list(result.get('english', [])))
        self.page.set_lang_text("jp", self._format_file_list(result.get('japanese', [])))
        self.page.set_lang_text("kr", self._format_file_list(result.get('korean', [])))
        self.page.set_lang_text("ins", self._format_file_list(result.get('instrumental', [])))
        self.page.set_lang_text("unknown", self._format_file_list(result.get('unknown', [])))
        self.page.set_lang_text("other", self._format_file_list(result.get('other', [])))

        current_mode_text = self.page.combo_result_mode.currentText()
        self.page.set_export_mode(current_mode_text)

    def _clear_result_display(self):
        self.page.clear_all_lang_text()

    def _format_file_list(self, file_list):
        lines = []
        for idx, f in enumerate(file_list, 1):
            lines.append(f"{idx}. {f['name']}")
        return f"共 {len(file_list)} 首\n\n" + "\n".join(lines)

    def _on_result_mode_changed(self, mode_text):
        key = self._mode_text_to_key(mode_text)
        if key and key in self.results:
            self._display_result(self.results[key])
        elif key == 'merged':
            if 'mode3' in self.results and 'mode4' in self.results:
                merged = ClassifyPipeline.merge_results(self.results['mode3'], self.results['mode4'])
                self.results['merged'] = merged
                self._display_result(merged)
            else:
                self._clear_result_display()
        else:
            self._clear_result_display()
        self.page.set_export_mode(mode_text)

    # ============================================================
    # 4. 模式4（复核）
    # ============================================================
    def _update_enhanced_button_state(self):
        try:
            if self.is_task_running:
                self.page.set_enhanced_button_state(False, "（任务执行中，请等待完成）", "#888")
                return

            folder = self.page.edit_enhanced_folder.text().strip()
            if folder and os.path.isdir(folder):
                file_list = get_music_files(folder)
                file_count = len(file_list)
                limit = int(self.page.combo_enhanced_limit.currentText())
                if file_count == 0:
                    pass
                elif file_count <= limit:
                    self.page.set_enhanced_button_state(True, f"（独立文件夹，共 {file_count} 个文件，可执行模式4）", "#52c41a")
                    return
                else:
                    self.page.set_enhanced_button_state(
                        False,
                        f"（文件数量 {file_count} 超过上限 {limit}，请增大上限或减少文件）",
                        "#d4380d"
                    )
                    return

            if 'mode3' not in self.results:
                self.page.set_enhanced_button_state(False, "（请先执行严格模式或选择独立文件夹）", "#888")
                return

            inst_count = len(self.results['mode3'].get('instrumental', []))
            limit = int(self.page.combo_enhanced_limit.currentText())
            if inst_count == 0:
                self.page.set_enhanced_button_state(False, "（无纯音乐需要复核）", "#888")
            elif inst_count <= limit:
                self.page.set_enhanced_button_state(True, f"（纯音乐数量 {inst_count}，可执行模式4）", "#52c41a")
            else:
                self.page.set_enhanced_button_state(
                    False,
                    f"（纯音乐数量 {inst_count} 超过上限 {limit}，请增大上限或减少文件）",
                    "#d4380d"
                )
        except Exception as e:
            logger.error(f"更新模式4按钮状态失败: {e}")
            self.page.set_enhanced_button_state(False, "（按钮状态更新异常，请检查控制台日志）", "#888")

    def _browse_enhanced_folder(self):
        folder = QFileDialog.getExistingDirectory(self.parent, "选择纯音乐文件夹")
        if folder:
            self.page.set_enhanced_folder_text(folder)
            self._update_enhanced_button_state()

    def _run_enhanced(self):
        folder = self.page.edit_enhanced_folder.text().strip()
        if folder and os.path.isdir(folder):
            file_list = get_music_files(folder)
            if not file_list:
                FeedbackHelper.show_warn(self.parent, "该文件夹下未扫描到音频文件")
                return
            reply = FeedbackHelper.show_confirm(
                self.parent,
                "确认执行",
                f"将对 {len(file_list)} 个文件进行模式4复核（独立文件夹），是否继续？"
            )
            if not reply:
                return
            self._do_enhanced(file_list)
        else:
            if 'mode3' not in self.results:
                FeedbackHelper.show_warn(self.parent, "请先执行严格模式（模式3）或选择独立文件夹")
                return
            inst_list = self.results['mode3'].get('instrumental', [])
            if not inst_list:
                FeedbackHelper.show_warn(self.parent, "当前没有纯音乐需要复核")
                return
            limit = int(self.page.combo_enhanced_limit.currentText())
            if len(inst_list) > limit:
                FeedbackHelper.show_warn(self.parent, f"纯音乐数量 {len(inst_list)} 超过上限 {limit}")
                return
            reply = FeedbackHelper.show_confirm(
                self.parent,
                "确认复核",
                f"将对 {len(inst_list)} 首纯音乐进行模式4复核，是否继续？"
            )
            if not reply:
                return
            self._do_enhanced(inst_list)

    def _do_enhanced(self, file_list):
        folder = self.page.edit_enhanced_folder.text().strip()
        self.is_independent_mode4 = (folder and os.path.isdir(folder))

        self.enhanced_start_time = time.time()
        self.current_mode_key = 'mode4'
        self.page.btn_enhanced.setEnabled(False)
        self.page.set_direct_buttons(False, True)
        self.page.classify_progress_bar.setValue(0)
        self.page.classify_progress_bar.setProgress(0, "模式4复核中...")

        self.is_task_running = True
        self.page.btn_cancel_classify.setEnabled(True)
        self.page.btn_classify.setEnabled(False)

        model_text = self.page.combo_model.currentText()
        model_name = "small" if "small" in model_text.lower() else "base"
        device_text = self.page.combo_device.currentText()
        device = "cuda" if "gpu" in device_text.lower() else ("cpu" if "cpu" in device_text.lower() else "auto")

        pipeline = None
        try:
            pipeline = ClassifyPipeline(ClassifyMode.ENHANCED, model_name=model_name, device=device)
            self.current_worker = EnhancedWorker(pipeline, file_list, is_independent=self.is_independent_mode4)
            self.current_worker.progress_signal.connect(self._update_enhanced_progress)
            self.current_worker.finished_signal.connect(self._on_enhanced_finished)
            self.current_worker.error_signal.connect(self._on_enhanced_error)
            self.current_worker.start()
        except Exception as e:
            logger.error(f"创建 EnhancedWorker 失败: {e}")
            if pipeline:
                pipeline._cleanup_audio_resources()
            self.is_task_running = False
            self.page.set_direct_buttons(True, False)
            self.page.btn_enhanced.setEnabled(True)
            self.page.classify_progress_bar.reset()
            FeedbackHelper.show_error(self.parent, f"启动模式4失败: {str(e)}")

    def _update_enhanced_progress(self, percent, msg):
        self.page.classify_progress_bar.setProgress(percent, f"模式4复核 {percent}% - {msg}")

    def _on_enhanced_finished(self, result):
        self.is_task_running = False
        self.page.set_direct_buttons(True, False)
        self._update_enhanced_button_state()

        self.current_worker = None

        if not result:
            logger.info("模式4复核被取消")
            self.page.btn_enhanced.setEnabled(True)
            self.page.classify_progress_bar.reset()
            self.enhanced_start_time = None
            return

        key = 'independent_mode4' if self.is_independent_mode4 else 'mode4'
        self.results[key] = result
        self._update_mode_combos()

        mode_name = "独立文件夹(模式4)" if self.is_independent_mode4 else "模式4（复核）"
        self.page.set_result_mode(mode_name)
        self.page.set_export_mode(mode_name)

        self._display_result(result)
        self.page.classify_progress_bar.setValue(100)
        self.page.btn_enhanced.setEnabled(True)
        self.page.btn_cancel_classify.setEnabled(False)

        if self.enhanced_start_time:
            elapsed = time.time() - self.enhanced_start_time
            logger.info(f"模式4复核完成，总耗时 {elapsed:.2f} 秒")
            FeedbackHelper.show_success(self.parent, f"模式4复核完成，总耗时 {elapsed:.2f} 秒")
            self.enhanced_start_time = None
        else:
            FeedbackHelper.show_success(self.parent, "模式4复核完成")

        if hasattr(self.parent, '_update_analysis_preview'):
            self.parent._update_analysis_preview()

    def _on_enhanced_error(self, err_msg):
        self.is_task_running = False
        self.page.set_direct_buttons(True, False)
        self.page.btn_enhanced.setEnabled(True)
        self._update_enhanced_button_state()
        self.page.classify_progress_bar.reset()
        self.enhanced_start_time = None
        self.current_worker = None
        FeedbackHelper.show_error(self.parent, f"复核失败：{err_msg}")

    # ============================================================
    # 5. 导出分类
    # ============================================================
    def _export_classify(self):
        mode_text = self.page.combo_export_mode.currentText()
        key = self._mode_text_to_key(mode_text)
        if key not in self.results:
            if key == 'merged':
                if 'mode3' in self.results and 'mode4' in self.results:
                    self.results['merged'] = ClassifyPipeline.merge_results(self.results['mode3'], self.results['mode4'])
                else:
                    FeedbackHelper.show_warn(self.parent, "合并结果需要模式3和模式4都存在")
                    return
            else:
                FeedbackHelper.show_warn(self.parent, "该模式结果不存在，请先执行对应分类")
                return

        result_data = self.results[key]

        selected_map = {}
        if self.page.check_cn.isChecked():
            selected_map["中文歌曲"] = result_data.get('chinese', [])
        if self.page.check_en.isChecked():
            selected_map["英语歌曲"] = result_data.get('english', [])
        if self.page.check_jp.isChecked():
            selected_map["日语歌曲"] = result_data.get('japanese', [])
        if self.page.check_kr.isChecked():
            selected_map["韩语歌曲"] = result_data.get('korean', [])
        if self.page.check_ins.isChecked():
            selected_map["纯音乐"] = result_data.get('instrumental', [])
        if self.page.check_unknown.isChecked():
            selected_map["未分类"] = result_data.get('unknown', [])
        if self.page.check_other.isChecked():
            selected_map["其他歌曲"] = result_data.get('other', [])

        if not selected_map:
            FeedbackHelper.show_warn(self.parent, "请勾选需要导出的分类")
            return

        # 从输入框读取导出路径
        root_folder = self.page.edit_export_dir.text().strip()
        if not root_folder:
            FeedbackHelper.show_warn(self.parent, "请点击「浏览」选择导出文件夹")
            return
        if not os.path.isabs(root_folder):
            root_folder = os.path.join(os.getcwd(), root_folder)
        os.makedirs(root_folder, exist_ok=True)

        sub_folder_name = mode_text.replace("（", "_").replace("）", "").replace(" ", "_")
        export_folder = os.path.join(root_folder, sub_folder_name)
        os.makedirs(export_folder, exist_ok=True)

        total_count = 0
        errors = []
        for sub_name, song_list in selected_map.items():
            if not song_list:
                continue
            sub_folder = os.path.join(export_folder, sub_name)
            try:
                os.makedirs(sub_folder, exist_ok=True)
                for f in song_list:
                    src = f['path']
                    if os.path.exists(src):
                        dest = os.path.join(sub_folder, os.path.basename(src))
                        try:
                            shutil.copy2(src, dest)
                            total_count += 1
                        except Exception as e:
                            errors.append(f"{src}: {str(e)}")
            except Exception as e:
                errors.append(f"{sub_name}: {str(e)}")

        self.last_export_folder = export_folder
        self.page.set_direct_open_export_folder_enabled(True)

        if errors:
            FeedbackHelper.show_warn(self.parent, f"成功导出 {total_count} 首，错误：\n" + "\n".join(errors[:5]))
        else:
            FeedbackHelper.show_success(self.parent, f"已成功导出 {total_count} 首歌曲到文件夹：\n{export_folder}")

    def _browse_export_location(self):
        """浏览选择导出文件夹，路径显示在输入框中"""
        folder = QFileDialog.getExistingDirectory(
            self.parent,
            "选择导出文件夹",
            self.page.edit_export_dir.text().strip() or os.getcwd()
        )
        if folder:
            self.page.edit_export_dir.setText(folder)

    def _open_export_folder(self):
        folder = getattr(self, "last_export_folder", "")
        if not folder:
            FeedbackHelper.show_warn(self.parent, "尚未导出文件，请先导出")
            return
        if not os.path.isabs(folder):
            folder = os.path.join(os.getcwd(), folder)
        if not os.path.exists(folder):
            FeedbackHelper.show_warn(self.parent, f"文件夹不存在：{folder}，请先导出文件")
            return
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl
        QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def _on_check_changed(self, lang_key: str, checked: bool):
        # 处理语种复选框变化，当前仅记录日志，无需额外操作
        logger.debug(f"语种 {lang_key} 勾选状态：{checked}")