from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QStackedWidget, QScrollArea, QFrame, QButtonGroup, \
    QGridLayout
from PySide6.QtCore import Qt, Signal

from qfluentwidgets import (
    TitleLabel, BodyLabel, PushButton, PrimaryPushButton,
    CardWidget, SegmentedWidget, LineEdit, TextEdit, ComboBox,
    CheckBox, DoubleSpinBox
)
from ui.widgets.simple_radio import SimpleRadioButton
from ui.widgets.progress_with_text import ProgressWithText, ProgressDisplayMode
from ui.widgets.no_wheel_spinbox import NoWheelDoubleSpinBox

class AnalysisPage(QWidget):
    """
    分析导出页面（Fluent 组件版，SegmentedWidget 切换）
    信号：所有交互通过信号发送到控制器
    """

    # ===== Tab1：正确分类管理 信号 =====
    cm_browse_signal = Signal()
    cm_export_text_signal = Signal()
    cm_export_csv_signal = Signal()
    cm_set_correct_signal = Signal()

    # ===== Tab2：数据导出 信号 =====
    load_correct_signal = Signal()
    export_csv_signal = Signal()
    export_md_signal = Signal()
    data_source_changed_signal = Signal(str)

    # ===== Tab3：策略测试 信号 =====
    strategy_import_signal = Signal()
    strategy_execute_signal = Signal()
    strategy_export_csv_signal = Signal()
    strategy_export_md_signal = Signal()
    strategy_reset_signal = Signal()
    strategy_mode_changed_signal = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("analysisPage")
        self._init_ui()
        self._bind_signals()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(14)

        # ---- 标题 ----
        self.label_title = TitleLabel("分类结果 & 分析导出")
        self.label_title.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.label_title)

        # ---- SegmentedWidget 切换栏（带左右边距，与内容对齐） ----
        # 创建一个容器，用于给 SegmentedWidget 添加左右边距
        segmented_container = QWidget()
        segmented_container.setObjectName("segmentedContainer")
        segmented_container_layout = QHBoxLayout(segmented_container)
        segmented_container_layout.setContentsMargins(10, 0, 10, 0)  # 左右 10px 边距，上下为 0
        segmented_container_layout.setSpacing(0)

        # 将 SegmentedWidget 放入容器
        self.segmented = SegmentedWidget()
        self.segmented.addItem("cm", "正确分类管理")
        self.segmented.addItem("export", "数据导出")
        self.segmented.addItem("strategy", "策略测试")
        self.segmented.setCurrentItem("cm")
        segmented_container_layout.addWidget(self.segmented)

        # 将容器添加到主布局
        layout.addWidget(segmented_container)

        # ---- 堆叠内容 ----
        self.stacked = QStackedWidget()

        # Tab1：正确分类管理
        self.tab_cm = QWidget()
        self._init_cm_tab()
        self.stacked.addWidget(self.tab_cm)

        # Tab2：数据导出
        self.tab_export = QWidget()
        self._init_export_tab()
        self.stacked.addWidget(self.tab_export)

        # Tab3：策略测试
        self.tab_strategy = QWidget()
        self._init_strategy_tab()
        self.stacked.addWidget(self.tab_strategy)

        layout.addWidget(self.stacked, 1)

        # 连接切换信号
        self.segmented.currentItemChanged.connect(self._on_tab_changed)

    # ============================================================
    # Tab1：正确分类管理（带滚动条）
    # ============================================================
    def _init_cm_tab(self):
        # ---- 滚动容器 ----
        scroll_area = QScrollArea(self.tab_cm)
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        # 滚动区域背景透明，跟随页面背景
        scroll_area.setStyleSheet("""
            QScrollArea {
                background: transparent;
                border: none;
            }
        """)

        # ---- 滚动内容 ----
        scroll_content = QWidget()
        layout = QVBoxLayout(scroll_content)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(12)

        tip = BodyLabel("从语种文件夹/语种文本/数据表生成正确分类数据，供「数据导出」使用。")
        tip.setWordWrap(True)
        tip.setStyleSheet("color: #666; padding: 4px 0;")
        layout.addWidget(tip)

        # ---- 来源选择 ----
        card_source = CardWidget()
        card_source_layout = QVBoxLayout(card_source)
        card_source_layout.setContentsMargins(16, 14, 16, 14)
        card_source_layout.setSpacing(8)

        source_title = BodyLabel("选择来源")
        source_title.setStyleSheet("font-weight: bold; color: #1f2937;")
        card_source_layout.addWidget(source_title)

        source_row = QHBoxLayout()
        source_row.setSpacing(12)

        # ===== 三个单选按钮（等宽平均分布） =====
        self.radio_cm_folder = SimpleRadioButton("语种文件夹（自动遍历子文件夹）")
        self.radio_cm_folder.setChecked(True)
        self.radio_cm_folder.setFontSize(10)  # 字体稍小，适配长文本
        self.radio_cm_folder.setCircleSize(14)
        self.radio_cm_folder.setCheckedColor("#10b981")
        # 不设置固定宽度

        self.radio_cm_text = SimpleRadioButton("语种文本（.txt）")
        self.radio_cm_text.setFontSize(10)
        self.radio_cm_text.setCircleSize(14)
        self.radio_cm_text.setCheckedColor("#10b981")

        self.radio_cm_csv = SimpleRadioButton("正确分类数据表（.csv）")
        self.radio_cm_csv.setFontSize(10)
        self.radio_cm_csv.setCircleSize(14)
        self.radio_cm_csv.setCheckedColor("#10b981")

        # ---- 互斥组 ----
        self.radio_cm_group = QButtonGroup()
        self.radio_cm_group.setExclusive(True)
        self.radio_cm_group.addButton(self.radio_cm_folder)
        self.radio_cm_group.addButton(self.radio_cm_text)
        self.radio_cm_group.addButton(self.radio_cm_csv)

        # ---- 等宽拉伸 ----
        source_row.addWidget(self.radio_cm_folder, 1)
        source_row.addWidget(self.radio_cm_text, 1)
        source_row.addWidget(self.radio_cm_csv, 1)
        source_row.addStretch()
        card_source_layout.addLayout(source_row)

        layout.addWidget(card_source)

        # ---- 路径选择 ----
        path_row = QHBoxLayout()
        self.btn_cm_browse = PrimaryPushButton("选择文件夹/文件")
        self.label_cm_status = BodyLabel("未选择")
        self.label_cm_status.setStyleSheet("color: #9ca3af;")
        path_row.addWidget(self.btn_cm_browse)
        path_row.addWidget(self.label_cm_status)
        path_row.addStretch()
        layout.addLayout(path_row)

        # ---- 预览 ----
        layout.addWidget(BodyLabel("预览："))
        self.text_cm_preview = TextEdit()
        self.text_cm_preview.setReadOnly(True)
        self.text_cm_preview.setMinimumHeight(150)
        self.text_cm_preview.setPlaceholderText("选择来源后，此处显示正确分类数据预览")
        layout.addWidget(self.text_cm_preview)

        # ---- 操作按钮 ----
        btn_row = QHBoxLayout()
        self.btn_cm_export_text = PushButton("导出文本")
        self.btn_cm_export_csv = PushButton("导出数据表")
        self.btn_cm_set_correct = PrimaryPushButton("设为当前正确分类")
        btn_row.addWidget(self.btn_cm_export_text)
        btn_row.addWidget(self.btn_cm_export_csv)
        btn_row.addWidget(self.btn_cm_set_correct)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        layout.addStretch()

        # ---- 装配滚动 ----
        scroll_area.setWidget(scroll_content)
        tab_layout = QVBoxLayout(self.tab_cm)
        tab_layout.setContentsMargins(0, 0, 0, 0)
        tab_layout.addWidget(scroll_area)

    # ============================================================
    # Tab2：数据导出（带滚动条）
    # ============================================================
    def _init_export_tab(self):
        # ---- 滚动容器 ----
        scroll_area = QScrollArea(self.tab_export)
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll_area.setStyleSheet("""
            QScrollArea {
                background: transparent;
                border: none;
            }
        """)

        # ---- 滚动内容 ----
        scroll_content = QWidget()
        layout = QVBoxLayout(scroll_content)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(12)

        # ---- 加载正确分类 ----
        load_row = QHBoxLayout()
        self.btn_load_correct = PrimaryPushButton("加载正确分类文本")
        self.label_correct_status = BodyLabel("未加载")
        self.label_correct_status.setStyleSheet("color: #9ca3af;")
        load_row.addWidget(self.btn_load_correct)
        load_row.addWidget(self.label_correct_status)
        load_row.addStretch()
        layout.addLayout(load_row)

        # ---- 数据源 ----
        source_row = QHBoxLayout()
        source_row.addWidget(BodyLabel("数据源："))
        self.combo_data_source = ComboBox()
        self.combo_data_source.addItems(["模式3（严格）", "模式4（复核）", "合并(模式3+4)"])
        source_row.addWidget(self.combo_data_source)
        source_row.addStretch()
        layout.addLayout(source_row)

        # ---- 导出按钮 ----
        btn_row = QHBoxLayout()
        self.btn_export_csv = PrimaryPushButton("导出CSV")
        self.btn_export_md = PrimaryPushButton("复制Markdown表格")
        btn_row.addWidget(self.btn_export_csv)
        btn_row.addWidget(self.btn_export_md)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        # ---- 加载详情 ----
        layout.addWidget(BodyLabel("加载详情："))
        self.text_load_detail = TextEdit()
        self.text_load_detail.setReadOnly(True)
        self.text_load_detail.setMaximumHeight(100)
        self.text_load_detail.setPlaceholderText("加载正确分类文本后，此处显示各语种加载数量")
        layout.addWidget(self.text_load_detail)

        # ---- 预览 ----
        layout.addWidget(BodyLabel("预览："))
        self.text_analysis_preview = TextEdit()
        self.text_analysis_preview.setReadOnly(True)
        self.text_analysis_preview.setPlaceholderText("执行分类并加载正确分类文本后，此处显示分析结果")
        layout.addWidget(self.text_analysis_preview)

        layout.addStretch()

        # ---- 装配滚动 ----
        scroll_area.setWidget(scroll_content)
        tab_layout = QVBoxLayout(self.tab_export)
        tab_layout.setContentsMargins(0, 0, 0, 0)
        tab_layout.addWidget(scroll_area)

    # ============================================================
    # Tab3：策略测试（带滚动条）
    # ============================================================
    def _init_strategy_tab(self):
        # ---- 滚动容器 ----
        scroll_area = QScrollArea(self.tab_strategy)
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll_area.setStyleSheet("""
            QScrollArea {
                background: transparent;
                border: none;
            }
        """)

        # ---- 滚动内容 ----
        scroll_content = QWidget()
        layout = QVBoxLayout(scroll_content)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(12)

        # ---- 提示 ----
        tip = BodyLabel("导入之前导出的CSV数据表，快速测试不同策略参数下的分类效果（不调用Whisper识别）")
        tip.setWordWrap(True)
        tip.setStyleSheet("color: #666; padding: 4px 0;")
        layout.addWidget(tip)

        # ---- 导入 ----
        import_row = QHBoxLayout()
        self.btn_strategy_import = PrimaryPushButton("导入数据表（CSV）")
        self.label_strategy_import_status = BodyLabel("未导入")
        self.label_strategy_import_status.setStyleSheet("color: #9ca3af;")
        import_row.addWidget(self.btn_strategy_import)
        import_row.addWidget(self.label_strategy_import_status)
        import_row.addStretch()
        layout.addLayout(import_row)

        # ---- 统计信息 ----
        self.text_strategy_info = TextEdit()
        self.text_strategy_info.setReadOnly(True)
        self.text_strategy_info.setMaximumHeight(80)
        self.text_strategy_info.setPlaceholderText("导入数据后，此处显示统计信息")
        layout.addWidget(self.text_strategy_info)

        # ---- 参数调整卡片 ----
        card_param = CardWidget()
        card_param_layout = QVBoxLayout(card_param)
        card_param_layout.setContentsMargins(16, 14, 16, 24)
        card_param_layout.setSpacing(8)

        param_title = BodyLabel("策略参数调整")
        param_title.setStyleSheet("font-weight: bold; color: #1f2937;")
        card_param_layout.addWidget(param_title)

        # ---- 参数调整网格布局 ----
        grid_layout = QGridLayout()
        grid_layout.setSpacing(15)
        grid_layout.setVerticalSpacing(8)

        # 第1行
        row = 0

        label1 = BodyLabel("高置信度阈值：")
        label1.setFixedWidth(110)
        grid_layout.addWidget(label1, row, 0)
        self.spin_high_conf = NoWheelDoubleSpinBox()
        self.spin_high_conf.setRange(0.1, 0.6)
        self.spin_high_conf.setSingleStep(0.05)
        self.spin_high_conf.setValue(0.3)
        self.spin_high_conf.setFixedWidth(80)
        grid_layout.addWidget(self.spin_high_conf, row, 1)

        label2 = BodyLabel("豁免阈值：")
        label2.setFixedWidth(110)
        grid_layout.addWidget(label2, row, 2)
        self.spin_exemption = NoWheelDoubleSpinBox()
        self.spin_exemption.setRange(0.1, 0.4)
        self.spin_exemption.setSingleStep(0.05)
        self.spin_exemption.setValue(0.25)
        self.spin_exemption.setFixedWidth(80)
        grid_layout.addWidget(self.spin_exemption, row, 3)

        label3 = BodyLabel("模式4阈值：")
        label3.setFixedWidth(110)
        grid_layout.addWidget(label3, row, 4)
        self.spin_mode4_threshold = NoWheelDoubleSpinBox()
        self.spin_mode4_threshold.setRange(0.3, 0.8)
        self.spin_mode4_threshold.setSingleStep(0.05)
        self.spin_mode4_threshold.setValue(0.55)
        self.spin_mode4_threshold.setFixedWidth(80)
        grid_layout.addWidget(self.spin_mode4_threshold, row, 5)

        # 第2行
        row = 1

        label4 = BodyLabel("最佳置信度豁免：")
        label4.setFixedWidth(110)
        grid_layout.addWidget(label4, row, 0)
        self.spin_best_conf_exemption = NoWheelDoubleSpinBox()
        self.spin_best_conf_exemption.setRange(0.4, 0.9)
        self.spin_best_conf_exemption.setSingleStep(0.05)
        self.spin_best_conf_exemption.setValue(0.7)
        self.spin_best_conf_exemption.setFixedWidth(80)
        grid_layout.addWidget(self.spin_best_conf_exemption, row, 1)

        label5 = BodyLabel("当前窗口数：")
        label5.setFixedWidth(110)
        grid_layout.addWidget(label5, row, 2)
        self.label_current_windows = BodyLabel("未导入数据")
        self.label_current_windows.setStyleSheet("color: #1677ff; font-weight: bold;")
        grid_layout.addWidget(self.label_current_windows, row, 3)

        self.btn_strategy_reset = PushButton("恢复默认配置")
        self.btn_strategy_reset.setObjectName("primaryBtn")
        grid_layout.addWidget(self.btn_strategy_reset, row, 5)
        grid_layout.setColumnMinimumWidth(5, 110)  # 第5列最小宽度130px
        grid_layout.setColumnStretch(5, 1)

        card_param_layout.addLayout(grid_layout)

        layout.addWidget(card_param)

        # ---- 执行行 ----
        exec_row = QHBoxLayout()
        self.combo_strategy_mode = ComboBox()
        self.combo_strategy_mode.addItems(["模式3（严格）", "模式4（复核）", "合并(模式3+4)"])
        self.combo_strategy_mode.setMinimumWidth(150)

        self.btn_strategy_execute = PrimaryPushButton("执行判定")
        self.btn_strategy_execute.setEnabled(False)

        self.label_strategy_result_summary = BodyLabel("请先导入数据表")
        self.label_strategy_result_summary.setStyleSheet("color: #888;")

        self.label_strategy_merge_hint = BodyLabel("（合并模式暂不支持策略测试）")
        self.label_strategy_merge_hint.setStyleSheet("color: #999; font-size: 11px;")

        exec_row.addWidget(self.combo_strategy_mode)
        exec_row.addWidget(self.btn_strategy_execute)
        exec_row.addWidget(self.label_strategy_result_summary)
        exec_row.addWidget(self.label_strategy_merge_hint)
        exec_row.addStretch()
        layout.addLayout(exec_row)

        # ---- 结果 ----
        layout.addWidget(BodyLabel("判定结果："))
        self.text_strategy_result = TextEdit()
        self.text_strategy_result.setReadOnly(True)
        self.text_strategy_result.setPlaceholderText("执行判定后，此处显示结果汇总和误判列表")
        layout.addWidget(self.text_strategy_result)

        # ---- 导出 ----
        export_row = QHBoxLayout()
        self.btn_strategy_export_csv = PushButton("导出CSV")
        self.btn_strategy_export_csv.setEnabled(False)
        self.btn_strategy_export_md = PushButton("复制Markdown表格")
        self.btn_strategy_export_md.setEnabled(False)
        export_row.addWidget(self.btn_strategy_export_csv)
        export_row.addWidget(self.btn_strategy_export_md)
        export_row.addStretch()
        layout.addLayout(export_row)

        layout.addStretch()

        # ---- 装配滚动 ----
        scroll_area.setWidget(scroll_content)
        tab_layout = QVBoxLayout(self.tab_strategy)
        tab_layout.setContentsMargins(0, 0, 0, 0)
        tab_layout.addWidget(scroll_area)

    def reset_strategy_params(self):
        """
        重置策略测试参数为配置文件中的默认值
        从 config.yaml 读取 thresholds 和 window 配置
        """
        from core.utils.config_loader import get_config
        cfg = get_config()
        thresholds = cfg.get("thresholds", {})
        window = cfg.get("window", {})

        # 设置各个 SpinBox 的值，如果配置中不存在则使用默认值
        self.spin_high_conf.setValue(thresholds.get("high_conf_ratio_threshold", 0.3))
        self.spin_exemption.setValue(thresholds.get("high_conf_ratio_exemption", 0.25))
        self.spin_best_conf_exemption.setValue(thresholds.get("best_conf_exemption", 0.7))
        self.spin_mode4_threshold.setValue(window.get("enhanced_instrumental_threshold", 0.55))

    def _bind_signals(self):
        """绑定内部信号（由控制器连接）"""
        # Tab1
        self.btn_cm_browse.clicked.connect(self.cm_browse_signal)
        self.btn_cm_export_text.clicked.connect(self.cm_export_text_signal)
        self.btn_cm_export_csv.clicked.connect(self.cm_export_csv_signal)
        self.btn_cm_set_correct.clicked.connect(self.cm_set_correct_signal)

        # Tab2
        self.btn_load_correct.clicked.connect(self.load_correct_signal)
        self.btn_export_csv.clicked.connect(self.export_csv_signal)
        self.btn_export_md.clicked.connect(self.export_md_signal)
        self.combo_data_source.currentTextChanged.connect(self.data_source_changed_signal)

        # Tab3
        self.btn_strategy_import.clicked.connect(self.strategy_import_signal)
        self.btn_strategy_execute.clicked.connect(self.strategy_execute_signal)
        self.btn_strategy_export_csv.clicked.connect(self.strategy_export_csv_signal)
        self.btn_strategy_export_md.clicked.connect(self.strategy_export_md_signal)
        self.btn_strategy_reset.clicked.connect(self.strategy_reset_signal)
        self.combo_strategy_mode.currentTextChanged.connect(self.strategy_mode_changed_signal)

    def _on_tab_changed(self, routeKey: str):
        index_map = {"cm": 0, "export": 1, "strategy": 2}
        self.stacked.setCurrentIndex(index_map.get(routeKey, 0))

    # ============================================================
    # 对外接口（供控制器更新 UI）
    # ============================================================

    def set_cm_status(self, text: str, is_success: bool = False):
        self.label_cm_status.setText(text)
        self.label_cm_status.setStyleSheet("color: #52c41a;" if is_success else "color: #9ca3af;")

    def set_cm_preview(self, text: str):
        self.text_cm_preview.setPlainText(text)

    def set_load_status(self, text: str, is_success: bool = False):
        self.label_correct_status.setText(text)
        self.label_correct_status.setStyleSheet("color: #52c41a;" if is_success else "color: #9ca3af;")

    def set_load_detail(self, text: str):
        self.text_load_detail.setPlainText(text)

    def set_analysis_preview(self, text: str):
        self.text_analysis_preview.setPlainText(text)

    def set_strategy_import_status(self, text: str, is_success: bool = False):
        self.label_strategy_import_status.setText(text)
        self.label_strategy_import_status.setStyleSheet("color: #52c41a;" if is_success else "color: #9ca3af;")

    def set_strategy_info(self, text: str):
        self.text_strategy_info.setPlainText(text)

    def set_strategy_result(self, text: str):
        self.text_strategy_result.setPlainText(text)

    def set_strategy_result_summary(self, text: str, is_success: bool = False):
        self.label_strategy_result_summary.setText(text)
        self.label_strategy_result_summary.setStyleSheet("color: #52c41a;" if is_success else "color: #888;")

    def set_current_windows(self, text: str):
        self.label_current_windows.setText(text)
        self.label_current_windows.setStyleSheet("color: #1677ff; font-weight: bold;")

    def set_strategy_export_enabled(self, enabled: bool):
        self.btn_strategy_export_csv.setEnabled(enabled)
        self.btn_strategy_export_md.setEnabled(enabled)

    def set_strategy_execute_enabled(self, enabled: bool):
        self.btn_strategy_execute.setEnabled(enabled)

    def get_strategy_mode(self) -> str:
        return self.combo_strategy_mode.currentText()

    def get_strategy_params(self) -> dict:
        return {
            "high_conf_ratio_threshold": self.spin_high_conf.value(),
            "high_conf_ratio_exemption": self.spin_exemption.value(),
            "best_conf_exemption": self.spin_best_conf_exemption.value(),
            "enhanced_instrumental_threshold": self.spin_mode4_threshold.value(),
        }

    def get_data_source(self) -> str:
        return self.combo_data_source.currentText()