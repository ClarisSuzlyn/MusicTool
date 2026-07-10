# -*- coding: utf-8 -*-
"""
diagnostic_page.py - 匹配诊断页面（带滚动条、布局紧凑版）

功能：
    解析音乐文件夹和分类文本文件夹，对比三列信息（文件名、歌名+歌手、歌名），快速定位不匹配的歌曲。

信号：
    music_folder_signal()           - 选择音乐文件夹
    text_folder_signal()            - 选择分类文本文件夹
    compare_signal()                - 执行比对
    export_csv_signal()             - 导出CSV报告
    export_md_signal()              - 复制Markdown报告
    export_text_result_signal()     - 导出解析结果
    export_only_changed_signal(bool) - 仅导出未匹配复选框变化
"""

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTextEdit,
    QScrollArea, QFrame
)
from PySide6.QtCore import Qt, Signal
from qfluentwidgets import TitleLabel, BodyLabel, PushButton, CardWidget, CheckBox


class DiagnosticPage(QWidget):
    """匹配诊断页面（Fluent 组件版，带滚动条）"""

    # ========== 信号定义 ==========
    music_folder_signal = Signal()
    text_folder_signal = Signal()
    compare_signal = Signal()
    export_csv_signal = Signal()
    export_md_signal = Signal()
    export_text_result_signal = Signal()
    export_only_changed_signal = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("diagnosticPage")

        # ============================================================
        # 1. 创建滚动容器（解决窗口被撑大的核心）
        # ============================================================
        # 创建滚动容器
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        # ===== 滚动条策略 =====
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)  # 禁用水平滚动条
        scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)  # 垂直按需显示
        # =====================

        # ============================================================
        # 2. 滚动内容载体（所有控件放在这里面）
        # ============================================================
        scroll_content = QWidget()
        content_layout = QVBoxLayout(scroll_content)
        content_layout.setContentsMargins(24, 16, 24, 20)   # 上下左右边距
        content_layout.setSpacing(12)                      # 控件间垂直间距

        # ============================================================
        # 3. 标题
        # ============================================================
        self.label_title = TitleLabel("匹配诊断工具")
        self.label_title.setAlignment(Qt.AlignCenter)
        content_layout.addWidget(self.label_title)

        # ============================================================
        # 4. 说明标签
        # ============================================================
        tip = BodyLabel(
            "解析音乐文件夹和分类文本文件夹，对比三列信息（文件名、歌名+歌手、歌名），快速定位不匹配的歌曲。"
        )
        tip.setWordWrap(True)
        tip.setStyleSheet("color: #666; padding: 4px 0;")
        content_layout.addWidget(tip)

        # ============================================================
        # 5. 双栏布局（左：音乐文件 / 右：分类文本）
        # ============================================================
        double_layout = QHBoxLayout()
        double_layout.setSpacing(16)      # 左右两栏之间的间距

        # ---------- 左栏：音乐文件 ----------
        left_widget = CardWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setSpacing(8)                         # 控件间垂直间距
        left_layout.setContentsMargins(16, 12, 16, 12)    # 卡片内边距

        left_title = BodyLabel("📂 音乐文件解析")
        left_title.setStyleSheet("font-weight: bold; color: #1f2937;")
        left_layout.addWidget(left_title)

        # 文件夹选择行
        left_row = QHBoxLayout()
        left_row.setSpacing(8)
        self.btn_music_folder = PushButton("选择文件夹")
        self.label_music_status = BodyLabel("未选择")
        self.label_music_status.setStyleSheet("color: #9ca3af;")
        left_row.addWidget(self.btn_music_folder)
        left_row.addWidget(self.label_music_status)
        left_row.addStretch()
        left_layout.addLayout(left_row)

        # 预览文本框（固定高度，不随窗口拉伸）
        self.text_music_preview = QTextEdit()
        self.text_music_preview.setReadOnly(True)
        self.text_music_preview.setFixedHeight(140)
        # ===== 新增：启用滚动条 =====
        self.text_music_preview.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.text_music_preview.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        # ============================
        self.text_music_preview.setPlaceholderText("选择音乐文件夹后，此处显示前三首歌曲的三列信息")
        left_layout.addWidget(self.text_music_preview)

        # 卡片底部无弹簧，让内容紧凑

        double_layout.addWidget(left_widget, 1)           # stretch=1 让卡片等宽

        # ---------- 右栏：分类文本 ----------
        right_widget = CardWidget()
        right_layout = QVBoxLayout(right_widget)
        right_layout.setSpacing(8)
        right_layout.setContentsMargins(16, 12, 16, 12)

        right_title = BodyLabel("📄 分类文本解析")
        right_title.setStyleSheet("font-weight: bold; color: #1f2937;")
        right_layout.addWidget(right_title)

        # 文件夹选择行 + 导出解析结果按钮
        right_row = QHBoxLayout()
        right_row.setSpacing(8)
        self.btn_text_folder = PushButton("选择文件夹")
        self.label_text_status = BodyLabel("未选择")
        self.label_text_status.setStyleSheet("color: #9ca3af;")
        self.btn_export_text_result = PushButton("导出解析结果")
        self.btn_export_text_result.setEnabled(False)
        self.btn_export_text_result.setObjectName("primaryBtn")
        right_row.addWidget(self.btn_text_folder)
        right_row.addWidget(self.label_text_status)
        right_row.addStretch()
        right_row.addWidget(self.btn_export_text_result)
        right_layout.addLayout(right_row)

        # 预览文本框（固定高度，不随窗口拉伸）
        self.text_text_preview = QTextEdit()
        self.text_text_preview.setReadOnly(True)
        self.text_text_preview.setFixedHeight(140)
        # ===== 新增：启用滚动条 =====
        self.text_text_preview.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.text_text_preview.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        # ============================
        self.text_text_preview.setPlaceholderText("选择分类文本文件夹后，此处显示前三首歌曲的三列信息")
        right_layout.addWidget(self.text_text_preview)

        double_layout.addWidget(right_widget, 1)

        # 将双栏布局加入内容
        content_layout.addLayout(double_layout)

        # ============================================================
        # 6. 比对按钮行
        # ============================================================
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(12)
        self.btn_compare = PushButton("执行比对")
        self.btn_compare.setObjectName("primaryBtn")
        self.btn_compare.setEnabled(False)
        self.label_result_summary = BodyLabel("请先选择音乐文件夹和分类文本文件夹")
        self.label_result_summary.setStyleSheet("color: #888;")
        btn_layout.addWidget(self.btn_compare)
        btn_layout.addWidget(self.label_result_summary)
        btn_layout.addStretch()
        content_layout.addLayout(btn_layout)

        # ============================================================
        # 7. 比对结果（固定高度，不随窗口拉伸）
        # ============================================================
        content_layout.addWidget(BodyLabel("比对结果（不匹配歌曲）："))
        self.text_result = QTextEdit()
        self.text_result.setReadOnly(True)
        self.text_result.setFixedHeight(180)
        # ===== 新增：启用滚动条 =====
        self.text_result.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.text_result.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        # ============================
        self.text_result.setPlaceholderText("执行比对后，此处显示不匹配的歌曲列表")
        content_layout.addWidget(self.text_result)

        # ============================================================
        # 8. 导出诊断报告（复选框 + 两个按钮）
        # ============================================================
        export_layout = QHBoxLayout()
        export_layout.setSpacing(12)
        self.check_export_only_unmatched = CheckBox("仅导出未匹配歌曲")
        self.check_export_only_unmatched.setChecked(False)
        export_layout.addWidget(self.check_export_only_unmatched)
        export_layout.addStretch()
        self.btn_export_csv = PushButton("导出CSV报告")
        self.btn_export_csv.setEnabled(False)
        self.btn_export_md = PushButton("复制Markdown报告")
        self.btn_export_md.setEnabled(False)
        export_layout.addWidget(self.btn_export_csv)
        export_layout.addWidget(self.btn_export_md)
        content_layout.addLayout(export_layout)

        # ============================================================
        # 9. 底部弹性占位（吸收多余垂直空间，让内容靠上）
        # ============================================================
        content_layout.addStretch()

        # ============================================================
        # 10. 将滚动内容设置到滚动容器，再设置到页面
        # ============================================================
        scroll_area.setWidget(scroll_content)

        # 页面主布局：只放滚动容器，无边距
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addWidget(scroll_area)

        # ============================================================
        # 11. 绑定信号
        # ============================================================
        self._bind_signals()

    def _bind_signals(self):
        """绑定按钮点击到信号（由控制器处理）"""
        self.btn_music_folder.clicked.connect(self.music_folder_signal)
        self.btn_text_folder.clicked.connect(self.text_folder_signal)
        self.btn_compare.clicked.connect(self.compare_signal)
        self.btn_export_csv.clicked.connect(self.export_csv_signal)
        self.btn_export_md.clicked.connect(self.export_md_signal)
        self.btn_export_text_result.clicked.connect(self.export_text_result_signal)
        self.check_export_only_unmatched.stateChanged.connect(
            lambda s: self.export_only_changed_signal.emit(s == 2)
        )