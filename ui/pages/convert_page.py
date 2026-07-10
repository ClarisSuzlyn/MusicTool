from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QStackedWidget, QScrollArea, QFrame
from PySide6.QtCore import Qt, Signal

from qfluentwidgets import (
    TitleLabel, BodyLabel, PushButton, PrimaryPushButton,
    CardWidget, SegmentedWidget, LineEdit, TextEdit, ComboBox,
    CheckBox
)
from ui.widgets.progress_with_text import ProgressWithText, ProgressDisplayMode


class ConvertPage(QWidget):
    """
    格式转换页面（Fluent 组件版，SegmentedWidget 切换）
    信号：所有交互通过信号发送到控制器
    """
    # Tab1 信号
    browse_source_signal = Signal()
    open_source_signal = Signal()
    sort_audio_signal = Signal()
    clean_temp_signal = Signal()
    scan_kugou_signal = Signal()
    manual_kugou_signal = Signal()
    batch_play_kgg_signal = Signal()
    launch_convert_signal = Signal()
    browse_decode_dir_signal = Signal()
    scan_quality_signal = Signal()
    play_pause_signal = Signal()
    play_cancel_signal = Signal()

    # Tab2 信号
    browse_gen_source_signal = Signal()
    open_gen_source_signal = Signal()
    browse_gen_output_signal = Signal()
    open_gen_output_signal = Signal()
    start_gen_transcode_signal = Signal()
    cancel_gen_transcode_signal = Signal()

    # 日志/进度更新信号
    log_append_signal = Signal(str)
    sort_progress_signal = Signal(int, str)
    play_progress_signal = Signal(int, str)
    gen_progress_signal = Signal(int, str)
    quality_report_signal = Signal(str)
    gen_log_append_signal = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("convertPage")
        self._init_ui()
        self._bind_signals()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(14)

        # ---- 标题 ----
        self.label_title = TitleLabel("音频格式转换工具")
        self.label_title.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.label_title)

        # ---- SegmentedWidget 切换栏（带左右边距，与内容对齐） ----
        segmented_container = QWidget()
        segmented_container.setObjectName("segmentedContainer")
        segmented_container_layout = QHBoxLayout(segmented_container)
        segmented_container_layout.setContentsMargins(10, 0, 10, 0)
        segmented_container_layout.setSpacing(0)

        self.segmented = SegmentedWidget()
        self.segmented.addItem("kugou", "酷狗加密转换")
        self.segmented.addItem("general", "通用格式转换")
        self.segmented.setCurrentItem("kugou")
        segmented_container_layout.addWidget(self.segmented)

        layout.addWidget(segmented_container)

        # ---- 堆叠内容 ----
        self.stacked = QStackedWidget()

        # ---------- Tab1：酷狗加密转换 ----------
        self.tab_kugou = QWidget()
        self._init_kugou_tab()
        self.stacked.addWidget(self.tab_kugou)

        # ---------- Tab2：通用格式转换 ----------
        self.tab_general = QWidget()
        self._init_general_tab()
        self.stacked.addWidget(self.tab_general)

        layout.addWidget(self.stacked, 1)

        # 连接切换信号
        self.segmented.currentItemChanged.connect(self._on_tab_changed)

    # ============================================================
    # Tab1：酷狗加密转换
    # ============================================================
    def _init_kugou_tab(self):
        scroll = QScrollArea(self.tab_kugou)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        container = QWidget()
        scroll.setWidget(container)

        layout = QVBoxLayout(container)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(14)

        # ---- 区域1：源文件夹选择 ----
        card_source = CardWidget()
        card_source_layout = QVBoxLayout(card_source)
        card_source_layout.setContentsMargins(16, 14, 16, 14)
        card_source_layout.setSpacing(8)

        source_title = BodyLabel("源音乐文件夹")
        source_title.setStyleSheet("font-weight: bold; color: #1f2937;")
        card_source_layout.addWidget(source_title)

        source_row = QHBoxLayout()
        source_row.setSpacing(10)
        self.edit_convert_source = LineEdit()
        self.edit_convert_source.setPlaceholderText("选择包含kgg/kgm/kgma/mp3/flac的音乐文件夹")
        self.btn_browse_convert_source = PushButton("浏览")
        self.btn_open_source_dir = PushButton("打开文件夹")
        source_row.addWidget(self.edit_convert_source, 1)
        source_row.addWidget(self.btn_browse_convert_source)
        source_row.addWidget(self.btn_open_source_dir)
        card_source_layout.addLayout(source_row)

        layout.addWidget(card_source)

        # ---- 区域2：文件分片分类 ----
        card_sort = CardWidget()
        card_sort_layout = QVBoxLayout(card_sort)
        card_sort_layout.setContentsMargins(16, 14, 16, 14)
        card_sort_layout.setSpacing(8)

        sort_title = BodyLabel("文件分片分类 (区分kgg/kgm酷狗加密格式)")
        sort_title.setStyleSheet("font-weight: bold; color: #1f2937;")
        card_sort_layout.addWidget(sort_title)

        sort_row1 = QHBoxLayout()
        sort_row1.setSpacing(10)
        sort_row1.addWidget(BodyLabel("单文件夹上限："))
        self.combo_split_limit = ComboBox()
        self.combo_split_limit.addItems(["300首", "400首"])
        sort_row1.addWidget(self.combo_split_limit)

        self.check_copy_normal = CheckBox("同时分离普通mp3/flac")
        self.check_copy_normal.setChecked(True)
        sort_row1.addWidget(self.check_copy_normal)

        sort_row1.addStretch()

        self.btn_sort_audio = PrimaryPushButton("一键分类复制")
        sort_row1.addWidget(self.btn_sort_audio)

        # 调整：一键清理按钮移到分类按钮旁边
        self.btn_clean_temp = PushButton("一键清理所有分类副本")
        sort_row1.addWidget(self.btn_clean_temp)

        card_sort_layout.addLayout(sort_row1)

        # ---- 分类进度条 ----
        self.sort_progress_bar = ProgressWithText(display_mode=ProgressDisplayMode.OVERLAY)
        self.sort_progress_bar.setMinimumHeight(22)
        self.sort_progress_bar.setFormat("%p%")
        card_sort_layout.addWidget(self.sort_progress_bar)

        layout.addWidget(card_sort)

        # ---- 区域3：酷狗批量播放KGG ----
        card_play = CardWidget()
        card_play_layout = QVBoxLayout(card_play)
        card_play_layout.setContentsMargins(16, 14, 16, 14)
        card_play_layout.setSpacing(8)

        play_title = BodyLabel("KGG密钥缓存（仅kgg格式需要）")
        play_title.setStyleSheet("font-weight: bold; color: #1f2937;")
        card_play_layout.addWidget(play_title)

        play_row1 = QHBoxLayout()
        play_row1.setSpacing(10)
        self.edit_kugou_path = LineEdit()
        self.edit_kugou_path.setPlaceholderText("酷狗安装目录，自动检索或手动选择")
        self.btn_scan_kugou = PushButton("自动检索酷狗")
        self.btn_manual_kugou = PushButton("手动选择目录")
        play_row1.addWidget(self.edit_kugou_path, 1)
        play_row1.addWidget(self.btn_scan_kugou)
        play_row1.addWidget(self.btn_manual_kugou)
        card_play_layout.addLayout(play_row1)

        play_row2 = QHBoxLayout()
        play_row2.setSpacing(10)
        self.label_kgg_tip = BodyLabel("💡 KGG依赖本地VIP缓存密钥，会员过期可能解密失败")
        self.label_kgg_tip.setStyleSheet("color: #d4380d;")
        play_row2.addWidget(self.label_kgg_tip)
        play_row2.addStretch()

        self.btn_batch_play_kgg = PrimaryPushButton("批量播放所有分片KGG")
        self.btn_play_pause = PushButton("暂停")
        self.btn_play_pause.setEnabled(False)
        self.btn_play_cancel = PushButton("取消")
        self.btn_play_cancel.setEnabled(False)

        play_row2.addWidget(self.btn_batch_play_kgg)
        play_row2.addWidget(self.btn_play_pause)
        play_row2.addWidget(self.btn_play_cancel)
        card_play_layout.addLayout(play_row2)

        # ---- 播放进度条 ----
        self.play_progress_bar = ProgressWithText(display_mode=ProgressDisplayMode.OVERLAY)
        self.play_progress_bar.setMinimumHeight(22)
        self.play_progress_bar.setFormat("%p%")
        card_play_layout.addWidget(self.play_progress_bar)

        layout.addWidget(card_play)

        # ---- 区域4：启动转换工具 ----
        card_launch = CardWidget()
        card_launch_layout = QVBoxLayout(card_launch)
        card_launch_layout.setContentsMargins(16, 14, 16, 14)
        card_launch_layout.setSpacing(8)

        launch_title = BodyLabel("开源解密转换工具")
        launch_title.setStyleSheet("font-weight: bold; color: #1f2937;")
        card_launch_layout.addWidget(launch_title)

        launch_row = QHBoxLayout()
        launch_row.setSpacing(10)
        tip_label = BodyLabel(
            '基于开源项目 <a href="https://github.com/skxxxkx666/Kugo-Music-Converter">Kugo-Music-Converter</a> 实现，点击启动后在浏览器中操作解密'
        )
        tip_label.setOpenExternalLinks(True)
        tip_label.setWordWrap(True)
        launch_row.addWidget(tip_label, 1)

        self.btn_launch_convert = PrimaryPushButton("启动解密转换工具")
        launch_row.addWidget(self.btn_launch_convert)
        card_launch_layout.addLayout(launch_row)

        layout.addWidget(card_launch)

        # ---- 区域5：音质检测 ----
        card_quality = CardWidget()
        card_quality_layout = QVBoxLayout(card_quality)
        card_quality_layout.setContentsMargins(16, 14, 16, 14)
        card_quality_layout.setSpacing(8)

        quality_title = BodyLabel("解密后音质批量检测")
        quality_title.setStyleSheet("font-weight: bold; color: #1f2937;")
        card_quality_layout.addWidget(quality_title)

        quality_row1 = QHBoxLayout()
        quality_row1.setSpacing(10)
        self.edit_decode_output = LineEdit()
        self.edit_decode_output.setPlaceholderText("选择解密后的音频输出文件夹")

        # 调整：批量检测音质移到浏览右侧
        self.btn_browse_decode_dir = PushButton("浏览")
        self.btn_scan_quality = PrimaryPushButton("批量检测音质")
        quality_row1.addWidget(self.edit_decode_output, 1)
        quality_row1.addWidget(self.btn_browse_decode_dir)
        quality_row1.addSpacing(20)          # 隔开一点距离
        quality_row1.addWidget(self.btn_scan_quality)

        card_quality_layout.addLayout(quality_row1)

        self.text_quality_report = TextEdit()
        self.text_quality_report.setReadOnly(True)
        self.text_quality_report.setPlaceholderText("音质检测报告将显示在此处")
        self.text_quality_report.setMinimumHeight(100)
        card_quality_layout.addWidget(self.text_quality_report)

        layout.addWidget(card_quality)

        # ---- 操作日志 ----
        self.text_convert_log = TextEdit()
        self.text_convert_log.setReadOnly(True)
        self.text_convert_log.setPlaceholderText("操作日志...")
        self.text_convert_log.setMinimumHeight(110)
        layout.addWidget(self.text_convert_log)

        layout.addStretch()

        tab_layout = QVBoxLayout(self.tab_kugou)
        tab_layout.setContentsMargins(0, 0, 0, 0)
        tab_layout.addWidget(scroll)

    # ============================================================
    # Tab2：通用格式转换
    # ============================================================
    def _init_general_tab(self):
        scroll = QScrollArea(self.tab_general)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        container = QWidget()
        scroll.setWidget(container)

        layout = QVBoxLayout(container)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(16)

        # ---- 原始路径 ----
        card_src = CardWidget()
        card_src_layout = QVBoxLayout(card_src)
        card_src_layout.setContentsMargins(16, 14, 16, 14)
        card_src_layout.setSpacing(8)

        src_title = BodyLabel("原始音乐路径")
        src_title.setStyleSheet("font-weight: bold; color: #1f2937;")
        card_src_layout.addWidget(src_title)

        src_row = QHBoxLayout()
        src_row.setSpacing(10)
        self.edit_gen_source = LineEdit()
        self.btn_gen_browse_src = PushButton("浏览")
        self.btn_gen_open_src = PushButton("打开")
        src_row.addWidget(self.edit_gen_source, 1)
        src_row.addWidget(self.btn_gen_browse_src)
        src_row.addWidget(self.btn_gen_open_src)
        card_src_layout.addLayout(src_row)

        layout.addWidget(card_src)

        # ---- 保存路径 ----
        card_out = CardWidget()
        card_out_layout = QVBoxLayout(card_out)
        card_out_layout.setContentsMargins(16, 14, 16, 14)
        card_out_layout.setSpacing(8)

        out_title = BodyLabel("保存音乐路径")
        out_title.setStyleSheet("font-weight: bold; color: #1f2937;")
        card_out_layout.addWidget(out_title)

        out_row = QHBoxLayout()
        out_row.setSpacing(10)
        self.edit_gen_output = LineEdit()
        self.edit_gen_output.setText("./convert_output")
        self.btn_gen_browse_out = PushButton("浏览")
        self.btn_gen_open_out = PushButton("打开")
        out_row.addWidget(self.edit_gen_output, 1)
        out_row.addWidget(self.btn_gen_browse_out)
        out_row.addWidget(self.btn_gen_open_out)
        card_out_layout.addLayout(out_row)

        layout.addWidget(card_out)

        # ---- 格式码率选择 ----
        card_fmt = CardWidget()
        card_fmt_layout = QVBoxLayout(card_fmt)
        card_fmt_layout.setContentsMargins(16, 14, 16, 14)
        card_fmt_layout.setSpacing(8)

        fmt_title = BodyLabel("转换设置")
        fmt_title.setStyleSheet("font-weight: bold; color: #1f2937;")
        card_fmt_layout.addWidget(fmt_title)

        fmt_row = QHBoxLayout()
        fmt_row.setSpacing(15)
        fmt_row.addWidget(BodyLabel("原格式："))
        self.combo_gen_src_fmt = ComboBox()
        self.combo_gen_src_fmt.addItems(["自动识别", "MP3", "FLAC", "OGG", "WAV", "M4A"])
        self.combo_gen_src_fmt.setMinimumWidth(100)
        fmt_row.addWidget(self.combo_gen_src_fmt)

        fmt_row.addWidget(BodyLabel("目标格式："))
        self.combo_gen_target_fmt = ComboBox()
        self.combo_gen_target_fmt.addItems(["MP3", "FLAC", "WAV"])
        self.combo_gen_target_fmt.setMinimumWidth(100)
        fmt_row.addWidget(self.combo_gen_target_fmt)

        fmt_row.addWidget(BodyLabel("码率："))
        self.combo_gen_bitrate = ComboBox()
        self.combo_gen_bitrate.addItems(["128k", "192k", "256k", "320k", "无损"])
        self.combo_gen_bitrate.setCurrentText("320k")
        self.combo_gen_bitrate.setMinimumWidth(90)
        fmt_row.addWidget(self.combo_gen_bitrate)

        # ===== 弹簧放在按钮前面，让按钮靠右 =====
        fmt_row.addStretch()

        self.btn_start_gen_transcode = PrimaryPushButton("开始转换")
        self.btn_start_gen_transcode.setMinimumWidth(100)
        self.btn_start_gen_transcode.setFixedHeight(36)
        fmt_row.addWidget(self.btn_start_gen_transcode)

        card_fmt_layout.addLayout(fmt_row)

        layout.addWidget(card_fmt)

        # ---- 通用转换进度条 + 取消按钮（同一行） ----
        progress_layout = QHBoxLayout()
        progress_layout.setSpacing(10)

        self.gen_progress_bar = ProgressWithText(display_mode=ProgressDisplayMode.OVERLAY)
        self.gen_progress_bar.setMinimumHeight(22)
        self.gen_progress_bar.setFormat("%p%")
        progress_layout.addWidget(self.gen_progress_bar, 1)  # 占剩余空间

        self.btn_cancel_gen_transcode = PushButton("取消转换")
        self.btn_cancel_gen_transcode.setEnabled(False)
        self.btn_cancel_gen_transcode.setFixedWidth(90)
        progress_layout.addWidget(self.btn_cancel_gen_transcode)

        layout.addLayout(progress_layout)

        # ---- 转换日志（固定高度 320px） ----
        self.text_gen_log = TextEdit()
        self.text_gen_log.setReadOnly(True)
        self.text_gen_log.setPlaceholderText("转换日志...")
        self.text_gen_log.setMinimumHeight(320)
        self.text_gen_log.setMaximumHeight(320)      # 固定高度
        layout.addWidget(self.text_gen_log)

        layout.addStretch()

        tab_layout = QVBoxLayout(self.tab_general)
        tab_layout.setContentsMargins(0, 0, 0, 0)
        tab_layout.addWidget(scroll)

    def _bind_signals(self):
        """绑定内部信号（由控制器连接）"""
        # Tab1 按钮信号
        self.btn_browse_convert_source.clicked.connect(self.browse_source_signal)
        self.btn_open_source_dir.clicked.connect(self.open_source_signal)
        self.btn_sort_audio.clicked.connect(self.sort_audio_signal)
        self.btn_clean_temp.clicked.connect(self.clean_temp_signal)
        self.btn_scan_kugou.clicked.connect(self.scan_kugou_signal)
        self.btn_manual_kugou.clicked.connect(self.manual_kugou_signal)
        self.btn_batch_play_kgg.clicked.connect(self.batch_play_kgg_signal)
        self.btn_launch_convert.clicked.connect(self.launch_convert_signal)
        self.btn_browse_decode_dir.clicked.connect(self.browse_decode_dir_signal)
        self.btn_scan_quality.clicked.connect(self.scan_quality_signal)
        self.btn_play_pause.clicked.connect(self.play_pause_signal)
        self.btn_play_cancel.clicked.connect(self.play_cancel_signal)

        # Tab2 按钮信号
        self.btn_gen_browse_src.clicked.connect(self.browse_gen_source_signal)
        self.btn_gen_open_src.clicked.connect(self.open_gen_source_signal)
        self.btn_gen_browse_out.clicked.connect(self.browse_gen_output_signal)
        self.btn_gen_open_out.clicked.connect(self.open_gen_output_signal)
        self.btn_start_gen_transcode.clicked.connect(self.start_gen_transcode_signal)
        self.btn_cancel_gen_transcode.clicked.connect(self.cancel_gen_transcode_signal)

    def _on_tab_changed(self, routeKey: str):
        index_map = {"kugou": 0, "general": 1}
        self.stacked.setCurrentIndex(index_map.get(routeKey, 0))

    # ============================================================
    # 对外接口（用于控制器更新 UI）
    # ============================================================
    def append_convert_log(self, msg: str):
        self.text_convert_log.append(msg)
        self.text_convert_log.verticalScrollBar().setValue(
            self.text_convert_log.verticalScrollBar().maximum()
        )

    def append_gen_log(self, msg: str):
        self.text_gen_log.append(msg)
        self.text_gen_log.verticalScrollBar().setValue(
            self.text_gen_log.verticalScrollBar().maximum()
        )

    def set_sort_progress(self, percent: int, msg: str):
        """更新分类进度（状态显示在进度条中间）"""
        self.sort_progress_bar.setProgress(percent, msg)

    def set_play_progress(self, percent: int, msg: str):
        """更新播放进度（状态显示在进度条中间）"""
        self.play_progress_bar.setProgress(percent, msg)

    def set_gen_progress(self, percent: int, msg: str):
        """更新通用转换进度（状态显示在进度条中间）"""
        self.gen_progress_bar.setProgress(percent, msg)

    def set_quality_report(self, report: str):
        self.text_quality_report.setPlainText(report)

    def reset_play_buttons(self):
        self.btn_batch_play_kgg.setEnabled(True)
        self.btn_play_pause.setEnabled(False)
        self.btn_play_cancel.setEnabled(False)
        self.btn_play_pause.setText("暂停")
        self.play_progress_bar.reset()