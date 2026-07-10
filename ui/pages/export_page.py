from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QStackedWidget, QLabel
from PySide6.QtCore import Qt

from qfluentwidgets import (
    TitleLabel, BodyLabel, PushButton, CardWidget, SegmentedWidget
)


class ExportPage(QWidget):
    """歌单导出页面（Fluent 组件版，SegmentedWidget 切换）"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("exportPage")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(25, 20, 25, 20)
        layout.setSpacing(14)

        # ===== 标题 =====
        self.label_title = TitleLabel("歌单导出工具")
        self.label_title.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.label_title)

        # ===== SegmentedWidget 切换栏 =====
        self.segmented = SegmentedWidget()
        self.segmented.addItem("kugou", "酷狗歌单导出")
        self.segmented.addItem("other", "其他平台歌单迁移")
        self.segmented.setCurrentItem("kugou")
        layout.addWidget(self.segmented)

        # ===== 堆叠内容 =====
        self.stacked = QStackedWidget()

        # ---------- Tab1：酷狗歌单导出 ----------
        self.tab_kugou = QWidget()
        kugou_layout = QVBoxLayout(self.tab_kugou)
        kugou_layout.setSpacing(16)
        kugou_layout.setContentsMargins(0, 10, 0, 10)

        # 功能说明卡片
        self.card_kugou_tip = CardWidget()
        tip_layout = QVBoxLayout(self.card_kugou_tip)
        tip_layout.setSpacing(6)
        tip_layout.setContentsMargins(16, 14, 16, 14)

        tip_title = BodyLabel("📌 功能说明")
        tip_title.setStyleSheet("font-weight: bold; color: #1f2937;")
        tip_layout.addWidget(tip_title)

        # 普通说明文字（BodyLabel 保持原样）
        tips = [
            "• 本功能调用第三方开源工具 kugou-exporter，仅做启动入口",
            "• 启动后会自动打开浏览器，需手动扫码登录酷狗账号",
            "• 歌单导出操作在浏览器页面中完成，支持导出 JSON/CSV/TXT 格式",
            "• 注意：exe 程序与 config.yaml 必须放在 tools/kugou_exporter/ 目录下",
            "• 程序退出时，如果工具仍在运行，会提示是否终止"
        ]
        for text in tips:
            label = BodyLabel(text)
            label.setWordWrap(True)
            tip_layout.addWidget(label)

        # ===== 高亮可点击的 GitHub 仓库链接（使用 QLabel + HTML） =====
        self.link_kugou_repo = QLabel(
            '• 项目地址：<a href="https://github.com/Steven-Qiang/kugou-exporter" '
            'style="color:#1677ff; text-decoration:none; font-weight:bold;">'
            'https://github.com/Steven-Qiang/kugou-exporter</a>'
        )
        self.link_kugou_repo.setOpenExternalLinks(True)
        self.link_kugou_repo.setWordWrap(True)
        tip_layout.addWidget(self.link_kugou_repo)
        # =============================================================

        kugou_layout.addWidget(self.card_kugou_tip)

        # 访问链接
        link_layout = QHBoxLayout()
        link_layout.addStretch()
        self.link_access = BodyLabel(
            '<a href="http://127.0.0.1:3000" style="color:#1677ff; text-decoration:none;">🌐 访问导出工具页面 → http://127.0.0.1:3000</a>'
        )
        self.link_access.setOpenExternalLinks(True)
        link_layout.addWidget(self.link_access)
        link_layout.addStretch()
        kugou_layout.addLayout(link_layout)

        # 切换按钮
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        self.btn_toggle_kugou = PushButton("🚀 启动酷狗导出工具")
        self.btn_toggle_kugou.setObjectName("primaryBtn")
        self.btn_toggle_kugou.setFixedSize(200, 42)
        btn_layout.addWidget(self.btn_toggle_kugou)
        btn_layout.addStretch()
        kugou_layout.addLayout(btn_layout)

        kugou_layout.addStretch()

        self.stacked.addWidget(self.tab_kugou)

        # ---------- Tab2：其他平台歌单迁移 ----------
        self.tab_other = QWidget()
        other_layout = QVBoxLayout(self.tab_other)
        other_layout.setSpacing(16)
        other_layout.setContentsMargins(0, 10, 0, 10)

        # 功能说明卡片
        self.card_other_tip = CardWidget()
        other_tip_layout = QVBoxLayout(self.card_other_tip)
        other_tip_layout.setSpacing(6)
        other_tip_layout.setContentsMargins(16, 14, 16, 14)

        other_title = BodyLabel("📌 功能说明")
        other_title.setStyleSheet("font-weight: bold; color: #1f2937;")
        other_tip_layout.addWidget(other_title)

        # 普通说明文字（BodyLabel 保持原样）
        other_tips = [
            "• 本功能跳转至第三方开源工具 GoMusic 在线版，仅做访问入口",
            "• 支持：网易云 / 汽水音乐 / QQ音乐 歌单迁移",
            "• 可迁移至 Apple Music / Youtube Music / Spotify 等平台",
            "• 所有操作均在网页端完成，本工具仅提供跳转入口"
        ]
        for text in other_tips:
            label = BodyLabel(text)
            label.setWordWrap(True)
            other_tip_layout.addWidget(label)

        # ===== 高亮可点击的 GitHub 仓库链接（使用 QLabel + HTML） =====
        self.link_other_repo = QLabel(
            '• 项目地址：<a href="https://github.com/Bistutu/GoMusic" '
            'style="color:#1677ff; text-decoration:none; font-weight:bold;">'
            'https://github.com/Bistutu/GoMusic</a>'
        )
        self.link_other_repo.setOpenExternalLinks(True)
        self.link_other_repo.setWordWrap(True)
        other_tip_layout.addWidget(self.link_other_repo)
        # =============================================================

        other_layout.addWidget(self.card_other_tip)

        # 访问按钮
        btn2_layout = QHBoxLayout()
        btn2_layout.addStretch()
        self.btn_open_other = PushButton("🌐 访问歌单迁移网站")
        self.btn_open_other.setObjectName("primaryBtn")
        self.btn_open_other.setFixedSize(200, 42)
        btn2_layout.addWidget(self.btn_open_other)
        btn2_layout.addStretch()
        other_layout.addLayout(btn2_layout)

        other_layout.addStretch()

        self.stacked.addWidget(self.tab_other)

        layout.addWidget(self.stacked, 1)

        # ===== 连接切换信号 =====
        self.segmented.currentItemChanged.connect(self._on_tab_changed)

    def _on_tab_changed(self, routeKey: str):
        """切换 Tab"""
        index_map = {
            "kugou": 0,
            "other": 1
        }
        idx = index_map.get(routeKey, 0)
        self.stacked.setCurrentIndex(idx)