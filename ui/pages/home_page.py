import os
import logging
from PySide6.QtCore import Qt, QRect, QSize, QTimer
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QSizePolicy, QApplication
from PySide6.QtGui import QPainter, QPixmap, QFont, QColor, QLinearGradient

try:
    from core.utils.logger_config import get_logger

    logger = get_logger(__name__)
except ImportError:
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger(__name__)


def _find_image_path() -> str | None:
    current_dir = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.path.join(current_dir, "assets", "images", "home_bg1.png"),
        os.path.join(os.path.dirname(current_dir), "assets", "images", "home_bg1.png"),
        os.path.join(os.path.dirname(os.path.dirname(current_dir)), "assets", "images", "home_bg1.png"),
        os.path.join(os.getcwd(), "assets", "images", "home_bg1.png"),
        "assets/images/home_bg1.png",
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return None


class HomePage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("homePage")
        self.setStyleSheet("QWidget#homePage { background-color: #f7f8fa; }")

        # 1. 加载图片
        image_path = _find_image_path()
        if image_path and os.path.exists(image_path):
            self.original_pixmap = QPixmap(image_path)
            logger.info(f"图片加载成功: {image_path}")
        else:
            self.original_pixmap = QPixmap()
            logger.warning("未找到图片")

        # 2. 主布局
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        self.main_layout.setSpacing(0)

        # 3. 底部固定区 (先添加)
        info_widget = self._create_info_section()
        # 底部固定，stretch=0
        self.main_layout.addWidget(info_widget, stretch=0)

        # 4. 【核心修复】延迟初始化 Banner
        QTimer.singleShot(0, self._delayed_init_banner)

        logger.info("HomePage 初始化完成 (等待延迟加载 Banner)")

    def _delayed_init_banner(self):
        """延迟执行的 Banner 初始化"""
        if hasattr(self, 'banner'):
            return

        # A. 创建 Banner
        self.banner = _AdaptiveBanner(self.original_pixmap, self)

        # B. 【关键修改】移除 stretch=1，改为 stretch=0
        # 这样 Banner 的高度将由其 sizeHint (450px) 和 MinimumHeight 决定，
        # 而不会被强制拉伸填满剩余空间。
        self.main_layout.insertWidget(0, self.banner, stretch=0)

        # C. 强制激活布局，应用新的尺寸策略
        self.main_layout.activate()
        self.banner.updateGeometry()

        # D. 预渲染，防止首帧闪烁
        if self.banner.width() > 0 and self.banner.height() > 0:
            self.banner.force_pre_render(self.banner.width(), self.banner.height())

        logger.info("Banner 已加载，布局策略：stretch=0 (尊重设定高度)")

    def _create_info_section(self):
        info_widget = QWidget()
        info_widget.setObjectName("homeInfo")
        info_widget.setStyleSheet(
            "QWidget#homeInfo { background-color: transparent; border-top: 1px solid rgba(0,0,0,0.05); }")
        info_widget.setFixedHeight(120)

        layout = QVBoxLayout(info_widget)
        layout.setSpacing(8)
        layout.setAlignment(Qt.AlignCenter)
        layout.setContentsMargins(0, 15, 0, 15)

        title = QLabel("MusicTool 音乐工具集")
        title.setFont(QFont("Microsoft YaHei", 20, QFont.Bold))
        title.setStyleSheet("color: #333333;")
        title.setAlignment(Qt.AlignCenter)

        desc = QLabel("一站式歌单比对、格式转换、匹配诊断与批量分类工具")
        desc.setFont(QFont("Microsoft YaHei", 13))
        desc.setStyleSheet("color: #667085;")
        desc.setAlignment(Qt.AlignCenter)

        layout.addWidget(title)
        layout.addWidget(desc)
        return info_widget


class _AdaptiveBanner(QWidget):
    def __init__(self, pixmap, parent=None):
        super().__init__(parent)
        self.original_pixmap = pixmap
        self.setObjectName("adaptiveBanner")
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setStyleSheet("background-color: transparent;")

        # ===== Size Policy 策略调整 =====
        # Horizontal: Expanding (宽度随窗口变)
        # Vertical: Preferred (高度优先由 sizeHint 决定，但也允许被拉伸)
        # 注意：由于 HomePage 中 stretch=0，这里 Preferred 会让它保持在 sizeHint 的高度
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

        # ===== 动态计算目标高度 =====
        screen = QApplication.primaryScreen()
        if parent := self.parent():
            if geo := parent.frameGeometry():
                screen = QApplication.screenAt(geo.center()) or screen

        dpi_ratio = screen.devicePixelRatio() if screen else 1.0

        # ==============================
        # 👇👇 在这里修改视觉高度 👇👇
        self.target_visual_height_px = 450  # 修改这个数字！(例如 480, 500)
        # ==============================

        self.target_logic_height = max(200, int(self.target_visual_height_px / dpi_ratio))

        logger.info(
            f"DPI: {dpi_ratio}, 设定目标高度: {self.target_logic_height} (逻辑), 对应视觉: {self.target_visual_height_px}px")

        # 设置最小高度，作为底线
        self.setMinimumHeight(self.target_logic_height)
        # 不设最大高度，允许在极端情况下（如用户手动拉伸窗口且 Layout 允许）变大
        self.setMaximumHeight(5000)

        self._cached_pixmap = None
        self._last_draw_size = None

        self._setup_title_overlay()

        if self.width() > 0 and self.height() > 0:
            self.force_pre_render(self.width(), self.height())

    def force_pre_render(self, w, h):
        """预渲染第一帧"""
        if w <= 0 or h <= 0: return
        self._last_draw_size = (w, h)
        self._cached_pixmap = self._generate_cover_pixmap(w, h)
        self.update()

    def _setup_title_overlay(self):
        self.title_widget = QWidget(self)
        self.title_widget.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.title_widget.setGeometry(0, 0, 1, 1)

        layout = QVBoxLayout(self.title_widget)
        layout.setSpacing(4)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)

        self.cn_label = QLabel("音乐工具集", self.title_widget)
        self.cn_label.setFont(QFont("Microsoft YaHei", 28, QFont.Bold))
        self.cn_label.setStyleSheet("color: white;")

        self.en_label = QLabel("MusicTool", self.title_widget)
        self.en_label.setFont(QFont("Segoe UI", 24, QFont.Bold))
        self.en_label.setStyleSheet("color: white; opacity: 0.95;")

        layout.addWidget(self.cn_label)
        layout.addWidget(self.en_label)
        self._update_title_pos()

    def _update_title_pos(self):
        margin = 20
        w = max(0, self.width() - 2 * margin)
        h = 120
        self.title_widget.setGeometry(margin, margin, w, h)

    def sizeHint(self) -> QSize:
        # 【核心】返回目标高度。当 stretch=0 时，Layout 会使用这个值。
        return QSize(1200, self.target_logic_height)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_title_pos()
        # 不清空缓存，依赖 paintEvent 检查

    def paintEvent(self, event):
        w = self.width()
        h = self.height()

        if w <= 0 or h <= 0:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        current_size = (w, h)
        if self._last_draw_size != current_size or self._cached_pixmap is None:
            self._last_draw_size = current_size
            self._cached_pixmap = self._generate_cover_pixmap(w, h)

        if self._cached_pixmap and not self._cached_pixmap.isNull():
            painter.drawPixmap(0, 0, w, h, self._cached_pixmap)
        else:
            painter.fillRect(0, 0, w, h, QColor("#a8c0ff"))

        self._draw_text_shadow(painter)

    def _draw_text_shadow(self, painter: QPainter):
        rect = self.title_widget.geometry()
        if rect.width() <= 0: return

        shadow_gradient = QLinearGradient(0, rect.y(), 0, rect.bottom())
        shadow_gradient.setColorAt(0, QColor(0, 0, 0, 100))
        shadow_gradient.setColorAt(0.4, QColor(0, 0, 0, 40))
        shadow_gradient.setColorAt(1, QColor(0, 0, 0, 0))

        expand_rect = QRect(rect.x() - 10, rect.y() - 10, rect.width() + 20, rect.height() + 20)
        painter.fillRect(expand_rect, shadow_gradient)

    def _generate_cover_pixmap(self, target_w, target_h):
        src_w = self.original_pixmap.width()
        src_h = self.original_pixmap.height()

        if src_w == 0 or src_h == 0:
            pm = QPixmap(target_w, target_h)
            pm.fill(QColor("#a8c0ff"))
            return pm

        scale_x = target_w / src_w
        scale_y = target_h / src_h
        scale = max(scale_x, scale_y)

        new_w = int(src_w * scale)
        new_h = int(src_h * scale)

        scaled = self.original_pixmap.scaled(
            new_w, new_h,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation
        )

        s_w = scaled.width()
        s_h = scaled.height()

        dx = max(0, (s_w - target_w) // 2)
        dy = max(0, (s_h - target_h) // 2)

        crop_w = min(target_w, s_w - dx)
        crop_h = min(target_h, s_h - dy)

        if crop_w <= 0 or crop_h <= 0:
            pm = QPixmap(target_w, target_h)
            pm.fill(QColor("#333333"))
            return pm

        cropped = scaled.copy(dx, dy, crop_w, crop_h)

        if cropped.size() != QSize(target_w, target_h):
            return cropped.scaled(target_w, target_h, Qt.AspectRatioMode.IgnoreAspectRatio,
                                  Qt.TransformationMode.SmoothTransformation)

        return cropped
