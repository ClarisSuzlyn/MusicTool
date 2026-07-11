from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel

from core.utils.path_utils import get_resource_path
from core.utils.quote_service import QuoteService
from core.utils.logger_config import get_logger

logger = get_logger(__name__)


class SideAvatarCard(QWidget):
    """侧边栏头像卡片，带动态标语（异步）"""

    def __init__(self):
        super().__init__()
        self.quote_service = QuoteService()
        self.quote_index = 0

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 40, 0, 10)
        lay.setSpacing(16)
        lay.setAlignment(Qt.AlignHCenter)

        # ---- 头像 ----
        icon_path = get_resource_path("assets/images/MT_icon_1.png")
        self.avatar = QLabel()
        self.avatar.setFixedSize(80, 80)
        pixmap = QPixmap(icon_path)
        if not pixmap.isNull():
            self.avatar.setPixmap(pixmap.scaled(80, 80, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        else:
            self.avatar.setText("MT")
            self.avatar.setStyleSheet(
                "font-size:30px; font-weight:bold; color:#bbb; border:2px solid #ddd; border-radius:40px;")
            self.avatar.setAlignment(Qt.AlignCenter)
            logger.warning(f"头像图片加载失败: {icon_path}")
        lay.addWidget(self.avatar)

        # ---- 标语显示 ----
        self.tip = QLabel("加载中...")
        self.tip.setStyleSheet("font-size:12px;color:#4b5563;")
        self.tip.setAlignment(Qt.AlignCenter)
        self.tip.setWordWrap(True)
        self.tip.setMaximumWidth(180)
        lay.addWidget(self.tip)

        # ---- 绑定异步信号 ----
        self.quote_service.quote_ready.connect(self._on_quote_ready)

        # ---- 启动时获取 ----
        QTimer.singleShot(100, self._update_quote)

        # ---- 定时刷新 ----
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._update_quote)
        self.timer.start(90000)

    def _update_quote(self):
        """触发语录获取（异步）"""
        self.quote_service.fetch_quote()

    def _on_quote_ready(self, quote: str, source: str):
        """收到语录（异步回调，不阻塞 UI）"""
        if source:
            display_text = f"{quote} —— {source}"
        else:
            display_text = quote

        if len(display_text) > 9:
            self.tip.setText(display_text[:9] + "...")
            self.tip.setToolTip(display_text)
        else:
            self.tip.setText(display_text)
            self.tip.setToolTip("")