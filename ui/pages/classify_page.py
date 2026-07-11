from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QStackedWidget, QScrollArea, QFrame, QListWidget, \
    QAbstractItemView, QSizePolicy, QLabel
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor

from qfluentwidgets import (
    TitleLabel, BodyLabel, PushButton, PrimaryPushButton,
    CardWidget, SegmentedWidget, LineEdit, TextEdit, ComboBox,
    CheckBox, RadioButton
)
from ui.widgets.progress_with_text import ProgressWithText, ProgressDisplayMode


class ClassifyPage(QWidget):
    """
    歌曲分类页面（Fluent 组件版，SegmentedWidget 切换）
    信号：所有交互通过信号发送到控制器
    """

    # ============================================================
    # 直接分类 Tab 信号
    # ============================================================
    direct_dir_signal = Signal()
    direct_start_signal = Signal()
    direct_cancel_signal = Signal()
    direct_export_signal = Signal()
    direct_enhanced_signal = Signal()
    direct_enhanced_folder_signal = Signal()
    direct_result_mode_changed_signal = Signal(str)
    direct_enhanced_limit_changed_signal = Signal(str)
    direct_device_changed_signal = Signal(str)
    direct_export_browse_signal = Signal()
    direct_open_export_folder_signal = Signal()
    direct_check_changed_signal = Signal(str, bool)  # 语种复选框

    # ============================================================
    # 歌单匹配 Tab 信号
    # ============================================================
    match_playlist_signal = Signal()
    match_dir_signal = Signal()
    match_start_signal = Signal()
    match_cancel_signal = Signal()
    match_export_signal = Signal()
    match_export_browse_signal = Signal()
    match_open_export_folder_signal = Signal()
    match_select_all_signal = Signal(bool)
    match_mode_changed_signal = Signal(str)
    match_show_best_signal = Signal(bool)
    match_search_signal = Signal(str)
    match_playlist_item_clicked_signal = Signal(dict)
    match_matched_item_clicked_signal = Signal(dict)
    match_export_cancel_signal = Signal()

    # ---- 模型状态接口 ----
    def show_model_status(self, model_name: str, status: str, is_ready: bool = True):
        """显示模型状态"""
        self.card_model_status.setVisible(True)
        if is_ready:
            self.model_status_icon.setText("✅")
            self.model_status_text.setText(f"模型 {model_name} 已就绪")
            self.model_status_text.setStyleSheet("color: #52c41a;")
        else:
            self.model_status_icon.setText("⏳")
            self.model_status_text.setText(f"模型 {model_name} {status}")
            self.model_status_text.setStyleSheet("color: #f59e0b;")

    def hide_model_status(self):
        """隐藏模型状态"""
        self.card_model_status.setVisible(False)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("classifyPage")
        self._init_ui()
        self._bind_signals()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(14)

        # ---- 标题 ----     消除黄色警告使用：text="歌曲分类 & 歌单匹配"即可
        self.label_title = TitleLabel("歌曲分类 & 歌单匹配")
        self.label_title.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.label_title)

        # ---- SegmentedWidget 切换栏（带左右边距，与内容对齐） ----
        segmented_container = QWidget()
        segmented_container.setObjectName("segmentedContainer")
        segmented_container_layout = QHBoxLayout(segmented_container)
        segmented_container_layout.setContentsMargins(10, 0, 10, 0)
        segmented_container_layout.setSpacing(0)

        self.segmented = SegmentedWidget()
        self.segmented.addItem("direct", "直接分类(按语言)")
        self.segmented.addItem("match", "歌单匹配(按文件)")
        self.segmented.setCurrentItem("direct")
        segmented_container_layout.addWidget(self.segmented)

        layout.addWidget(segmented_container)

        # ---- 堆叠内容 ----
        self.stacked = QStackedWidget()

        # Tab1：直接分类
        self.tab_direct = QWidget()
        self._init_direct_tab()
        self.stacked.addWidget(self.tab_direct)

        # Tab2：歌单匹配
        self.tab_match = QWidget()
        self._init_match_tab()
        self.stacked.addWidget(self.tab_match)

        layout.addWidget(self.stacked, 1)

        # 连接切换信号
        self.segmented.currentItemChanged.connect(self._on_tab_changed)

        # ---- 底部弹性占位 ----
        layout.addStretch()

    # ============================================================
    # Tab1：直接分类
    # ============================================================
    def _init_direct_tab(self):
        scroll = QScrollArea(self.tab_direct)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        container = QWidget()
        scroll.setWidget(container)

        layout = QVBoxLayout(container)
        layout.setSpacing(12)
        layout.setContentsMargins(10, 10, 10, 10)

        # ---- 文件夹选择 ----
        row_dir = QHBoxLayout()
        self.btn_dir = PrimaryPushButton("选择音乐文件夹")
        self.edit_dir = LineEdit()
        self.edit_dir.setReadOnly(True)
        row_dir.addWidget(self.btn_dir)
        row_dir.addWidget(self.edit_dir)
        layout.addLayout(row_dir)

        # ---- 分类精度模式卡片 ----
        card_mode = CardWidget()
        card_mode_layout = QVBoxLayout(card_mode)
        card_mode_layout.setSpacing(6)
        card_mode_layout.setContentsMargins(16, 14, 16, 14)

        mode_title = BodyLabel("分类精度模式")
        mode_title.setStyleSheet("font-weight: bold; color: #1f2937;")
        card_mode_layout.addWidget(mode_title)

        self.radio_mode_fast = RadioButton("快速模式：仅文件名识别（零耗时，准确率一般）")
        self.radio_mode_standard = RadioButton("标准模式：低置信文件音频校验（推荐，平衡速度与准确率）")
        self.radio_mode_strict = RadioButton("严格模式：全量文件音频校验（准确率最高，耗时较长）")
        self.radio_mode_standard.setChecked(True)

        mode_tip = BodyLabel(
            '• 标准模式仅对文件名无法确定的歌曲进行音频校验，精准区分纯音乐/带人声\n'
            '• 严格模式会对所有歌曲进行人声能量检测，纯音乐零漏判\n'
            '• 音频识别使用 Whisper 模型（base/small），首次使用需联网下载模型文件'
        )
        mode_tip.setWordWrap(True)
        mode_tip.setStyleSheet("color: #666;")

        card_mode_layout.addWidget(self.radio_mode_fast)
        card_mode_layout.addWidget(self.radio_mode_standard)
        card_mode_layout.addWidget(self.radio_mode_strict)
        card_mode_layout.addWidget(mode_tip)

        layout.addWidget(card_mode)

        # ---- 性能配置卡片 ----
        card_config = CardWidget()
        config_layout = QHBoxLayout(card_config)
        config_layout.setSpacing(15)
        config_layout.setContentsMargins(16, 14, 16, 14)

        config_layout.addWidget(BodyLabel("模型："))
        self.combo_model = ComboBox()
        self.combo_model.addItems(["small (推荐)", "base (快速)"])
        self.combo_model.setCurrentIndex(0)
        self.combo_model.setMinimumWidth(100)
        config_layout.addWidget(self.combo_model)

        config_layout.addWidget(BodyLabel("运算设备："))
        self.combo_device = ComboBox()
        self.combo_device.addItems(["自动 (推荐)", "GPU (CUDA)", "CPU"])
        self.combo_device.setCurrentIndex(0)
        self.combo_device.setMinimumWidth(120)
        config_layout.addWidget(self.combo_device)

        self.label_device_hint = BodyLabel("")
        self.label_device_hint.setStyleSheet("color: #666; font-size: 11px;")
        config_layout.addWidget(self.label_device_hint, 1)

        # ---- 模型状态显示（新增） ----
        card_model_status = CardWidget()
        card_model_status.setVisible(False)  # 默认隐藏
        card_model_status.setObjectName("cardModelStatus")
        card_model_status_layout = QHBoxLayout(card_model_status)
        card_model_status_layout.setContentsMargins(16, 8, 16, 8)
        card_model_status_layout.setSpacing(10)

        self.model_status_icon = QLabel("✅")
        self.model_status_text = BodyLabel("模型已就绪")
        self.model_status_text.setStyleSheet("color: #52c41a;")
        card_model_status_layout.addWidget(self.model_status_icon)
        card_model_status_layout.addWidget(self.model_status_text)
        card_model_status_layout.addStretch()

        layout.addWidget(card_model_status)
        self.card_model_status = card_model_status

        # ---- 开始分类按钮（放在性能配置卡片的右侧） ----
        self.btn_classify = PrimaryPushButton("开始分类")
        self.btn_classify.setMinimumWidth(120)
        self.btn_classify.setFixedHeight(34)
        config_layout.addWidget(self.btn_classify)

        layout.addWidget(card_config)

        # ---- 模式4复核卡片 ----
        card_enhanced = CardWidget()
        enhanced_layout = QVBoxLayout(card_enhanced)
        enhanced_layout.setSpacing(8)
        enhanced_layout.setContentsMargins(16, 14, 16, 14)

        enhanced_title = BodyLabel("模式4：纯音乐复核（对严格模式进一步复核分类或自行选择文件夹分类）")
        enhanced_title.setStyleSheet("font-weight: bold; color: #1f2937;")
        enhanced_layout.addWidget(enhanced_title)

        row_enhanced1 = QHBoxLayout()
        self.btn_enhanced = PushButton("执行模式4复核")
        self.btn_enhanced.setObjectName("primaryBtn")
        self.btn_enhanced.setEnabled(False)

        self.label_enhanced_limit = BodyLabel("文件数量上限：")
        self.combo_enhanced_limit = ComboBox()
        self.combo_enhanced_limit.addItems(["50", "100", "150", "200"])
        self.combo_enhanced_limit.setCurrentText("50")

        self.label_enhanced_info = BodyLabel("（请先执行严格模式）")
        self.label_enhanced_info.setStyleSheet("color: #888;")

        row_enhanced1.addWidget(self.btn_enhanced)
        row_enhanced1.addWidget(self.label_enhanced_limit)
        row_enhanced1.addWidget(self.combo_enhanced_limit)
        row_enhanced1.addWidget(self.label_enhanced_info)
        row_enhanced1.addStretch()
        enhanced_layout.addLayout(row_enhanced1)

        row_enhanced2 = QHBoxLayout()
        self.edit_enhanced_folder = LineEdit()
        self.edit_enhanced_folder.setPlaceholderText("可选：选择纯音乐文件夹独立执行模式4，留空则对模式3纯音乐复核")
        self.btn_enhanced_folder = PushButton("浏览")
        row_enhanced2.addWidget(self.edit_enhanced_folder)
        row_enhanced2.addWidget(self.btn_enhanced_folder)
        enhanced_layout.addLayout(row_enhanced2)

        layout.addWidget(card_enhanced)

        # ---- 进度条 + 取消按钮（同一行） ----
        progress_layout = QHBoxLayout()
        progress_layout.setSpacing(10)

        self.classify_progress_bar = ProgressWithText(display_mode=ProgressDisplayMode.OVERLAY)
        self.classify_progress_bar.setMinimumHeight(22)
        self.classify_progress_bar.setFormat("%p%")
        progress_layout.addWidget(self.classify_progress_bar, 1)  # 占满剩余空间

        self.btn_cancel_classify = PushButton("取消分类")
        self.btn_cancel_classify.setEnabled(False)
        self.btn_cancel_classify.setFixedWidth(80)
        progress_layout.addWidget(self.btn_cancel_classify)

        layout.addLayout(progress_layout)

        # ---- 查看结果模式 ----
        mode_selector_row = QHBoxLayout()
        mode_selector_row.addWidget(BodyLabel("查看结果模式："))
        self.combo_result_mode = ComboBox()
        self.combo_result_mode.addItems([
            "模式1（快速）", "模式2（标准）", "模式3（严格）",
            "模式4（复核）", "合并(模式3+4)", "独立文件夹(模式4)"
        ])
        self.combo_result_mode.setEnabled(False)
        mode_selector_row.addWidget(self.combo_result_mode)
        mode_selector_row.addStretch()
        layout.addLayout(mode_selector_row)

        # ---- 语种切换 ----
        self.lang_segmented = SegmentedWidget()
        self.lang_segmented.addItem("cn", "中文歌曲")
        self.lang_segmented.addItem("en", "英语歌曲")
        self.lang_segmented.addItem("jp", "日语歌曲")
        self.lang_segmented.addItem("kr", "韩语歌曲")
        self.lang_segmented.addItem("ins", "纯音乐")
        self.lang_segmented.addItem("unknown", "未分类")
        self.lang_segmented.addItem("other", "其他歌曲")
        self.lang_segmented.setCurrentItem("cn")
        layout.addWidget(self.lang_segmented)

        # ---- 语种结果堆叠 ----
        self.lang_stacked = QStackedWidget()

        # 中文
        self.tab_cn = QWidget()
        self.text_cn = TextEdit()
        self.text_cn.setReadOnly(True)
        QVBoxLayout(self.tab_cn).addWidget(self.text_cn)
        self.lang_stacked.addWidget(self.tab_cn)

        # 英语
        self.tab_en = QWidget()
        self.text_en = TextEdit()
        self.text_en.setReadOnly(True)
        QVBoxLayout(self.tab_en).addWidget(self.text_en)
        self.lang_stacked.addWidget(self.tab_en)

        # 日语
        self.tab_jp = QWidget()
        self.text_jp = TextEdit()
        self.text_jp.setReadOnly(True)
        QVBoxLayout(self.tab_jp).addWidget(self.text_jp)
        self.lang_stacked.addWidget(self.tab_jp)

        # 韩语
        self.tab_kr = QWidget()
        self.text_kr = TextEdit()
        self.text_kr.setReadOnly(True)
        QVBoxLayout(self.tab_kr).addWidget(self.text_kr)
        self.lang_stacked.addWidget(self.tab_kr)

        # 纯音乐
        self.tab_ins = QWidget()
        self.text_ins = TextEdit()
        self.text_ins.setReadOnly(True)
        QVBoxLayout(self.tab_ins).addWidget(self.text_ins)
        self.lang_stacked.addWidget(self.tab_ins)

        # 未分类
        self.tab_unknown = QWidget()
        self.text_unknown = TextEdit()
        self.text_unknown.setReadOnly(True)
        QVBoxLayout(self.tab_unknown).addWidget(self.text_unknown)
        self.lang_stacked.addWidget(self.tab_unknown)

        # 其他歌曲
        self.tab_other = QWidget()
        self.text_other = TextEdit()
        self.text_other.setReadOnly(True)
        QVBoxLayout(self.tab_other).addWidget(self.text_other)
        self.lang_stacked.addWidget(self.tab_other)

        layout.addWidget(self.lang_stacked, 1)

        # ---- 导出勾选 ----
        check_row = QHBoxLayout()
        self.check_cn = CheckBox("中文")
        self.check_en = CheckBox("英语")
        self.check_jp = CheckBox("日语")
        self.check_kr = CheckBox("韩语")
        self.check_ins = CheckBox("纯音乐")
        self.check_unknown = CheckBox("未分类")
        self.check_other = CheckBox("其他歌曲")

        check_row.addWidget(self.check_cn)
        check_row.addWidget(self.check_en)
        check_row.addWidget(self.check_jp)
        check_row.addWidget(self.check_kr)
        check_row.addWidget(self.check_ins)
        check_row.addWidget(self.check_unknown)
        check_row.addWidget(self.check_other)
        check_row.addStretch()
        layout.addLayout(check_row)

        # ---- 导出栏 ----
        export_row = QHBoxLayout()
        export_row.addWidget(BodyLabel("导出模式："))
        self.combo_export_mode = ComboBox()
        self.combo_export_mode.addItems([
            "模式1（快速）", "模式2（标准）", "模式3（严格）",
            "模式4（复核）", "合并(模式3+4)", "独立文件夹(模式4)"
        ])
        self.combo_export_mode.setEnabled(False)
        export_row.addWidget(self.combo_export_mode)

        export_row.addWidget(BodyLabel("导出位置："))
        self.btn_export_browse_location = PushButton("浏览")
        self.btn_export_browse_location.setMinimumSize(60, 30)
        export_row.addWidget(self.btn_export_browse_location)

        self.edit_export_dir = LineEdit()
        self.edit_export_dir.setPlaceholderText("点击「浏览」选择导出文件夹")
        export_row.addWidget(self.edit_export_dir, 1)  # stretch=1 让输入框占剩余空间

        self.btn_export_classify = PushButton("导出选中文件")
        export_row.addWidget(self.btn_export_classify)

        self.btn_direct_open_export_folder = PushButton("打开文件夹")
        self.btn_direct_open_export_folder.setEnabled(False)
        self.btn_direct_open_export_folder.setMinimumSize(80, 30)
        export_row.addWidget(self.btn_direct_open_export_folder)

        layout.addLayout(export_row)

        # 底部弹性占位
        layout.addStretch()

        tab_layout = QVBoxLayout(self.tab_direct)
        tab_layout.setContentsMargins(0, 0, 0, 0)
        tab_layout.addWidget(scroll)

    # ---- 动态更新下拉框内容 ----
    def update_result_mode_items(self, available_modes: list):
        """
        更新查看结果模式下拉框，仅显示可用的模式
        available_modes: 可用的模式文本列表，如 ["模式3（严格）", "模式4（复核）"]
        """
        self.combo_result_mode.clear()
        if available_modes:
            self.combo_result_mode.addItems(available_modes)
            self.combo_result_mode.setEnabled(True)
            # 自动选中第一个
            self.combo_result_mode.setCurrentIndex(0)
        else:
            self.combo_result_mode.setEnabled(False)

    def update_export_mode_items(self, available_modes: list):
        """
        更新导出模式下拉框，仅显示可用的模式
        available_modes: 可用的模式文本列表
        """
        self.combo_export_mode.clear()
        if available_modes:
            self.combo_export_mode.addItems(available_modes)
            self.combo_export_mode.setEnabled(True)
            self.combo_export_mode.setCurrentIndex(0)
        else:
            self.combo_export_mode.setEnabled(False)

    def set_result_mode_item_enabled(self, mode_text: str, enabled: bool):
        """
        设置查看结果模式下拉框中指定选项是否可用
        注意：需要先通过 QStandardItemModel 设置模型
        """
        # 通过 view 获取模型（兼容 qfluentwidgets.ComboBox）
        view = self.combo_result_mode.view()
        if view is None:
            return
        model = view.model()
        if model is None:
            return

        # 遍历所有项，找到匹配的文本
        for i in range(self.combo_result_mode.count()):
            if self.combo_result_mode.itemText(i) == mode_text:
                # 尝试作为 QStandardItemModel 处理
                from PySide6.QtGui import QStandardItemModel, QStandardItem
                if isinstance(model, QStandardItemModel):
                    item = model.item(i)
                    if item:
                        item.setEnabled(enabled)
                else:
                    # 非标准模型，使用 setData（可能不生效，但作为兜底）
                    index = model.index(i, 0)
                    model.setData(index, enabled, Qt.ItemDataRole.UserRole)
                return

    def set_export_mode_item_enabled(self, mode_text: str, enabled: bool):
        """
        设置导出模式下拉框中指定选项是否可用
        注意：需要先通过 QStandardItemModel 设置模型
        """
        view = self.combo_export_mode.view()
        if view is None:
            return
        model = view.model()
        if model is None:
            return

        for i in range(self.combo_export_mode.count()):
            if self.combo_export_mode.itemText(i) == mode_text:
                from PySide6.QtGui import QStandardItemModel, QStandardItem
                if isinstance(model, QStandardItemModel):
                    item = model.item(i)
                    if item:
                        item.setEnabled(enabled)
                else:
                    index = model.index(i, 0)
                    model.setData(index, enabled, Qt.ItemDataRole.UserRole)
                return

    # ============================================================
    # Tab2：歌单匹配
    # ============================================================
    def _init_match_tab(self):
        main_layout = QVBoxLayout(self.tab_match)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(8)

        # ---- 顶部固定区域 ----
        top_widget = QWidget()
        top_widget.setFixedHeight(130)
        top_layout = QVBoxLayout(top_widget)
        top_layout.setSpacing(6)
        top_layout.setContentsMargins(0, 0, 0, 0)

        row1 = QHBoxLayout()
        self.btn_playlist = PushButton("选择歌单文件")
        self.edit_playlist = LineEdit()
        self.edit_playlist.setReadOnly(True)
        row1.addWidget(self.btn_playlist)
        row1.addWidget(self.edit_playlist, 1)
        top_layout.addLayout(row1)

        row2 = QHBoxLayout()
        self.btn_match_dir = PushButton("选择音乐文件夹")
        self.edit_match_dir = LineEdit()
        self.edit_match_dir.setPlaceholderText("可直接粘贴文件夹路径，或点击右侧按钮选择")
        row2.addWidget(self.btn_match_dir)
        row2.addWidget(self.edit_match_dir, 1)
        top_layout.addLayout(row2)

        row3 = QHBoxLayout()
        row3.setSpacing(10)

        # ---- 左侧：开始匹配 + 取消匹配 ----
        self.btn_match = PrimaryPushButton("开始匹配")
        self.btn_match.setMinimumWidth(100)

        self.btn_cancel_match = PushButton("取消匹配")
        self.btn_cancel_match.setEnabled(False)
        self.btn_cancel_match.setMinimumWidth(80)

        row3.addWidget(self.btn_match)
        row3.addSpacing(8)
        row3.addWidget(self.btn_cancel_match)

        # 弹簧：把进度条推到右边
        row3.addStretch()

        # ---- 右侧：进度条 ----
        self.match_progress_bar = ProgressWithText(display_mode=ProgressDisplayMode.OVERLAY)
        self.match_progress_bar.setMinimumHeight(22)
        self.match_progress_bar.setFormat("匹配进度：%p%")
        self.match_progress_bar.setVisible(False)  # 默认隐藏
        row3.addWidget(self.match_progress_bar)

        top_layout.addLayout(row3)

        main_layout.addWidget(top_widget)

        # ---- 内容区域（去掉外层滚动条） ----
        # 直接创建内容布局，不包裹 QScrollArea
        content_widget = QWidget()
        content_layout = QVBoxLayout(content_widget)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(8)

        # ---- 匹配模式行 ----
        mode_row = QHBoxLayout()
        mode_row.setSpacing(10)
        mode_row.addWidget(BodyLabel("匹配模式："))
        self.combo_match_mode = ComboBox()
        self.combo_match_mode.addItems(["模糊匹配", "严格匹配", "去重"])
        self.combo_match_mode.setCurrentIndex(0)
        self.combo_match_mode.setMinimumWidth(100)
        mode_row.addWidget(self.combo_match_mode)

        self.check_show_best = CheckBox("只显示最佳匹配")
        self.check_show_best.setChecked(True)
        mode_row.addWidget(self.check_show_best)

        mode_row.addStretch()

        self.check_select_all = CheckBox("全选")
        self.check_select_all.setTristate(False)
        mode_row.addWidget(self.check_select_all)

        content_layout.addLayout(mode_row)

        # ---- 左右两栏 ----
        split_layout = QHBoxLayout()
        split_layout.setSpacing(12)

        # ---- 左侧歌单列表 ----
        left_container = QWidget()
        left_container.setStyleSheet("border: 1px solid #e5e7eb; border-radius: 6px;")
        left_container.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        left_vlayout = QVBoxLayout(left_container)
        left_vlayout.setContentsMargins(0, 0, 0, 0)
        left_vlayout.setSpacing(0)

        header_layout = QHBoxLayout()
        header_layout.setContentsMargins(8, 6, 8, 6)
        self.label_playlist_stat = BodyLabel("请先选择歌单并开始匹配")
        self.label_playlist_stat.setStyleSheet("color: #666;")
        header_layout.addWidget(self.label_playlist_stat, 1)

        self.edit_search = LineEdit()
        self.edit_search.setPlaceholderText("🔍 搜索歌名或歌手...")
        self.edit_search.setMinimumWidth(150)
        self.edit_search.setMinimumHeight(25)
        self.edit_search.setClearButtonEnabled(True)
        header_layout.addWidget(self.edit_search)

        left_vlayout.addLayout(header_layout)

        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setFrameShape(QFrame.Shape.NoFrame)
        left_scroll.setMinimumHeight(150)  # 从300改为180
        left_scroll.setStyleSheet("QScrollArea { border: none; }")

        self.list_playlist = QListWidget()
        self.list_playlist.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        left_scroll.setWidget(self.list_playlist)

        left_vlayout.addWidget(left_scroll)

        # 右侧匹配文件
        right_container = QWidget()
        right_container.setStyleSheet("border: 1px solid #e5e7eb; border-radius: 6px;")
        right_container.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        right_vlayout = QVBoxLayout(right_container)
        right_vlayout.setContentsMargins(0, 0, 0, 0)
        right_vlayout.setSpacing(0)

        right_label = BodyLabel("匹配文件（勾选导出）")
        right_label.setStyleSheet("color: #666; padding: 9px 10px;")
        right_vlayout.addWidget(right_label)

        right_scroll = QScrollArea()
        right_scroll.setWidgetResizable(True)
        right_scroll.setFrameShape(QFrame.Shape.NoFrame)
        right_scroll.setMinimumHeight(150)  # 从300改为180
        right_scroll.setStyleSheet("QScrollArea { border: none; }")

        self.list_matched = QListWidget()
        right_scroll.setWidget(self.list_matched)

        right_vlayout.addWidget(right_scroll)

        split_layout.addWidget(left_container, 3)
        split_layout.addWidget(right_container, 7)

        content_layout.addLayout(split_layout)

        # 将内容区域添加到主布局，拉伸
        main_layout.addWidget(content_widget, 1)

        # ---- 底部固定区域 ----
        bottom_widget = QWidget()
        bottom_widget.setFixedHeight(80)
        bottom_layout = QVBoxLayout(bottom_widget)
        bottom_layout.setSpacing(6)
        bottom_layout.setContentsMargins(0, 4, 0, 0)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self.btn_match_export = PushButton("导出选中歌曲")
        self.btn_match_export.setEnabled(False)
        self.btn_match_export.setMinimumWidth(120)

        self.btn_cancel_export = PushButton("取消导出")
        self.btn_cancel_export.setEnabled(False)

        self.btn_match_open_export_folder = PushButton("打开文件夹")
        self.btn_match_open_export_folder.setEnabled(False)

        btn_row.addWidget(self.btn_match_export)
        btn_row.addWidget(self.btn_cancel_export)
        btn_row.addWidget(self.btn_match_open_export_folder)
        btn_row.addStretch()

        bottom_layout.addLayout(btn_row)

        main_layout.addWidget(bottom_widget)

    # ============================================================
    # 内部信号绑定
    # ============================================================
    def _bind_signals(self):
        """绑定内部信号（由控制器连接）"""

        # ---- 直接分类 ----
        self.btn_dir.clicked.connect(self.direct_dir_signal)
        self.btn_classify.clicked.connect(self.direct_start_signal)
        self.btn_cancel_classify.clicked.connect(self.direct_cancel_signal)
        self.btn_export_classify.clicked.connect(self.direct_export_signal)
        self.btn_enhanced.clicked.connect(self.direct_enhanced_signal)
        self.btn_enhanced_folder.clicked.connect(self.direct_enhanced_folder_signal)
        self.combo_result_mode.currentTextChanged.connect(self.direct_result_mode_changed_signal)
        self.combo_enhanced_limit.currentTextChanged.connect(self.direct_enhanced_limit_changed_signal)
        self.combo_device.currentTextChanged.connect(self.direct_device_changed_signal)
        self.btn_export_browse_location.clicked.connect(self.direct_export_browse_signal)
        self.btn_direct_open_export_folder.clicked.connect(self.direct_open_export_folder_signal)

        # 语种复选框
        self.check_cn.stateChanged.connect(lambda s: self.direct_check_changed_signal.emit("cn", s == 2))
        self.check_en.stateChanged.connect(lambda s: self.direct_check_changed_signal.emit("en", s == 2))
        self.check_jp.stateChanged.connect(lambda s: self.direct_check_changed_signal.emit("jp", s == 2))
        self.check_kr.stateChanged.connect(lambda s: self.direct_check_changed_signal.emit("kr", s == 2))
        self.check_ins.stateChanged.connect(lambda s: self.direct_check_changed_signal.emit("ins", s == 2))
        self.check_unknown.stateChanged.connect(lambda s: self.direct_check_changed_signal.emit("unknown", s == 2))
        self.check_other.stateChanged.connect(lambda s: self.direct_check_changed_signal.emit("other", s == 2))

        # ---- 歌单匹配 ----
        self.btn_playlist.clicked.connect(self.match_playlist_signal)
        self.btn_match_dir.clicked.connect(self.match_dir_signal)
        self.btn_match.clicked.connect(self.match_start_signal)
        self.btn_cancel_match.clicked.connect(self.match_cancel_signal)
        self.btn_match_export.clicked.connect(self.match_export_signal)
        self.btn_match_open_export_folder.clicked.connect(self.match_open_export_folder_signal)
        self.check_select_all.stateChanged.connect(lambda s: self.match_select_all_signal.emit(s == 2))
        self.combo_match_mode.currentTextChanged.connect(self.match_mode_changed_signal)
        # 修改后
        self.check_show_best.stateChanged.connect(lambda s: self.match_show_best_signal.emit(s == 2))
        self.edit_search.textChanged.connect(self.match_search_signal)
        self.btn_cancel_export.clicked.connect(self.match_export_cancel_signal)

        self.lang_segmented.currentItemChanged.connect(self._on_lang_tab_changed)
        # 左侧歌单列表点击 → 提取数据后发射信号
        self.list_playlist.itemClicked.connect(
            lambda item: self.match_playlist_item_clicked_signal.emit(item.data(Qt.ItemDataRole.UserRole))
        )
        # 右侧匹配文件列表点击 → 提取数据后发射信号
        self.list_matched.itemClicked.connect(
            lambda item: self.match_matched_item_clicked_signal.emit(item.data(Qt.ItemDataRole.UserRole))
        )

    def _on_lang_tab_changed(self, routeKey: str):
        """切换语种结果 Tab"""
        index_map = {
            "cn": 0,
            "en": 1,
            "jp": 2,
            "kr": 3,
            "ins": 4,
            "unknown": 5,
            "other": 6
        }
        idx = index_map.get(routeKey, 0)
        self.lang_stacked.setCurrentIndex(idx)

    def _on_tab_changed(self, routeKey: str):
        index_map = {"direct": 0, "match": 1}
        self.stacked.setCurrentIndex(index_map.get(routeKey, 0))

    # ============================================================
    # 对外接口（供控制器更新 UI）
    # ============================================================

    # ---- 直接分类对外接口 ----
    def set_direct_progress(self, percent: int, status: str = ""):
        self.classify_progress_bar.setProgress(percent, status)

    def reset_direct_progress(self):
        self.classify_progress_bar.reset()

    def set_direct_buttons(self, classify_enabled: bool, cancel_enabled: bool):
        self.btn_classify.setEnabled(classify_enabled)
        self.btn_cancel_classify.setEnabled(cancel_enabled)

    def set_enhanced_button_state(self, enabled: bool, info_text: str, info_color: str = "#888"):
        self.btn_enhanced.setEnabled(enabled)
        self.label_enhanced_info.setText(info_text)
        self.label_enhanced_info.setStyleSheet(f"color: {info_color};")

    def set_result_mode_combo_enabled(self, enabled: bool):
        self.combo_result_mode.setEnabled(enabled)

    def set_export_mode_combo_enabled(self, enabled: bool):
        self.combo_export_mode.setEnabled(enabled)

    def set_result_mode(self, mode_text: str):
        idx = self.combo_result_mode.findText(mode_text)
        if idx >= 0:
            self.combo_result_mode.setCurrentIndex(idx)

    def set_export_mode(self, mode_text: str):
        idx = self.combo_export_mode.findText(mode_text)
        if idx >= 0:
            self.combo_export_mode.setCurrentIndex(idx)

    def set_lang_text(self, lang_key: str, text: str):
        mapping = {
            "cn": self.text_cn,
            "en": self.text_en,
            "jp": self.text_jp,
            "kr": self.text_kr,
            "ins": self.text_ins,
            "unknown": self.text_unknown,
            "other": self.text_other
        }
        if lang_key in mapping:
            mapping[lang_key].setPlainText(text)

    def clear_all_lang_text(self):
        self.text_cn.clear()
        self.text_en.clear()
        self.text_jp.clear()
        self.text_kr.clear()
        self.text_ins.clear()
        self.text_unknown.clear()
        self.text_other.clear()

    def set_direct_open_export_folder_enabled(self, enabled: bool):
        self.btn_direct_open_export_folder.setEnabled(enabled)

    def set_open_export_folder_enabled(self, enabled: bool):
        """设置直接分类 Tab 的【打开文件夹】按钮启用状态"""
        self.btn_direct_open_export_folder.setEnabled(enabled)

    def set_match_open_export_folder_enabled(self, enabled: bool):
        self.btn_match_open_export_folder.setEnabled(enabled)

    def set_enhanced_folder_text(self, text: str):
        self.edit_enhanced_folder.setText(text)

    def set_export_dir_text(self, text: str):
        self.edit_export_dir.setText(text)

    # ---- 歌单匹配对外接口 ----
    def set_match_progress(self, percent: int, status: str = ""):
        self.match_progress_bar.setProgress(percent, status)
        self.match_progress_bar.setVisible(True)

    def reset_match_progress(self):
        self.match_progress_bar.reset()
        self.match_progress_bar.setVisible(False)

    def set_match_buttons(self, match_enabled: bool, cancel_enabled: bool):
        self.btn_match.setEnabled(match_enabled)
        self.btn_cancel_match.setEnabled(cancel_enabled)

    def set_playlist_stat(self, text: str):
        self.label_playlist_stat.setText(text)

    def set_playlist_items(self, items: list):
        self.list_playlist.clear()
        for item in items:
            self.list_playlist.addItem(item)

    def set_matched_items(self, items: list):
        self.list_matched.clear()
        for item in items:
            self.list_matched.addItem(item)

    def clear_playlist_items(self):
        self.list_playlist.clear()

    def clear_matched_items(self):
        self.list_matched.clear()

    def set_match_export_buttons(self, export_enabled: bool, cancel_enabled: bool, open_enabled: bool):
        self.btn_match_export.setEnabled(export_enabled)
        self.btn_cancel_export.setEnabled(cancel_enabled)
        self.btn_match_open_export_folder.setEnabled(open_enabled)  # ← 修改这里

    def set_match_select_all(self, checked: bool):
        self.check_select_all.setChecked(checked)

    def set_match_search_text(self, text: str):
        self.edit_search.setText(text)

    def get_match_playlist_text(self) -> str:
        return self.edit_playlist.text()

    def get_match_dir_text(self) -> str:
        return self.edit_match_dir.text()

    def get_match_mode(self) -> str:
        return self.combo_match_mode.currentText()

    def get_match_show_best(self) -> bool:
        return self.check_show_best.isChecked()

    def get_match_search_text(self) -> str:
        return self.edit_search.text()

    def set_playlist_item_foreground(self, index: int, color: str):
        if 0 <= index < self.list_playlist.count():
            item = self.list_playlist.item(index)
            if item:
                item.setForeground(QColor(color))

    def set_matched_item_foreground(self, index: int, color: str):
        if 0 <= index < self.list_matched.count():
            item = self.list_matched.item(index)
            if item:
                item.setForeground(QColor(color))