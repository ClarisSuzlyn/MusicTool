# 解耦后版本：只做组装，不内嵌组件类和样式
import os
from PySide6.QtWidgets import QWidget, QHBoxLayout, QSpacerItem, QSizePolicy, QMessageBox
from PySide6.QtCore import Signal, QObject, QTimer
from PySide6.QtGui import QIcon
from qfluentwidgets import FluentWindow, FluentIcon as FIF, setCustomStyleSheet

# ===== 导入统一的路径工具和日志 =====
from core.utils.path_utils import get_resource_path
from core.utils.logger_config import get_logger
from ui.widgets.model_status_bar import ModelStatusBar
logger = get_logger(__name__)

# ===== 外部导入：自定义组件 =====
from ui.widgets.side_avatar_card import SideAvatarCard
from ui.widgets.bottom_icon_btn import BottomIconBtn

# ===== 外部导入：样式常量 =====
from ui.style.qss_res import NAV_LIGHT_QSS

# ===== 外部导入：页面 =====
from ui.pages.home_page import HomePage
from ui.pages.export_page import ExportPage
from ui.pages.compare_page import ComparePage
from ui.pages.convert_page import ConvertPage
from ui.pages.analysis_page import AnalysisPage
from ui.pages.classify_page import ClassifyPage
from ui.pages.diagnostic_page import DiagnosticPage

# ===== 外部导入：控制器 =====
from ui.controllers.compare_controller import CompareController
from ui.controllers.export_controller import ExportController
from ui.controllers.diagnostic_controller import DiagnosticController
from ui.controllers.kugou_convert_controller import KugouConvertController
from ui.controllers.general_convert_controller import GeneralConvertController
from ui.controllers.analysis_controller import AnalysisController
from ui.controllers.classify_direct_controller import ClassifyDirectController
from ui.controllers.classify_match_controller import ClassifyMatchController


class MainWindow(FluentWindow):
    control_kugou_signal = Signal()  # ✅ 类属性

    def __init__(self):
        super().__init__()
        self.kugou_is_playing = None

        # ===== 初始化分类结果存储（供分析导出使用） =====
        self.results = {}       # 存储分类结果（模式3/模式4等）
        self.correct_data = {}  # 存储正确分类数据

        self._init_window_base()
        self._init_sidebar_layout()

        self.classify_page = ClassifyPage()
        self._init_pages()
        self._load_config_to_ui()
        self._apply_nav_style()
        self.switchTo(self.home_page)

        # 连接酷狗控制信号
        self.control_kugou_signal.connect(self._main_thread_toggle_kugou)

        # ---- 模型后台下载状态条 ----
        self.model_status_bar = ModelStatusBar(self)
        self.model_status_bar.hide()

    def _init_window_base(self):
        """窗口基础参数：标题、图标、尺寸、居中"""
        self.setWindowTitle("MusicTool")

        # ===== 设置窗口图标（使用 get_resource_path 适配打包环境） =====
        icon_path = get_resource_path("assets/icons/MusTool.ico")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))
            from core.utils.path_utils import normalize_path

            logger.info(f"窗口图标加载成功: {normalize_path(icon_path)}")
        else:
            self.setWindowIcon(FIF.MUSIC.icon())
            logger.warning(f"窗口图标不存在，使用备用图标: {icon_path}")
        # ============================================================

        # 高DPI适配
        scale = self.screen().devicePixelRatio()
        self.resize(int(1280 / scale), int(800 / scale))

        # 窗口居中
        screen_rect = self.screen().availableGeometry()
        self.move(
            (screen_rect.width() - self.width()) // 2,
            (screen_rect.height() - self.height()) // 2
        )

    def _init_sidebar_layout(self):
        """侧边栏布局"""
        nav = self.navigationInterface

        # 侧边栏尺寸
        nav.setExpandWidth(180)
        nav.setCollapsible(False)
        nav.setMenuButtonVisible(False)
        nav.setReturnButtonVisible(False)

        # 获取布局容器
        panel = nav.panel
        vlayout = panel.vBoxLayout
        vlayout.setContentsMargins(12, 12, 12, 12)
        vlayout.setSpacing(10)

        # ===== 1. 顶部头像卡片 =====
        self.avatar_card = SideAvatarCard()
        vlayout.insertWidget(0, self.avatar_card)

        # ===== 2. 底部按钮容器 =====
        bottom_wrap = QWidget()
        blay = QHBoxLayout(bottom_wrap)
        blay.setContentsMargins(12, 0, 12, 16)
        blay.setSpacing(12)
        blay.addStretch()

        self.github_btn = BottomIconBtn(FIF.GITHUB, "访问项目Github仓库")
        self.github_btn.clicked.connect(self._on_github_clicked)
        blay.addWidget(self.github_btn)

        blay.addWidget(BottomIconBtn(FIF.HEART, "作者赞赏支持"))
        blay.addStretch()
        vlayout.addWidget(bottom_wrap)

        # ===== 3. 弹性占位 =====
        spacer = QSpacerItem(1, 1, QSizePolicy.Minimum, QSizePolicy.Expanding)
        vlayout.addSpacerItem(spacer)

    def _init_pages(self):
        """创建页面并注册导航"""
        # ---- 首页 ----
        self.home_page = HomePage()

        # ---- 歌单比对 ----
        self.compare_page = ComparePage()
        self.compare_controller = CompareController(self.compare_page, self)
        logger.info("ComparePage 创建成功")

        # ---- 歌单导出 ----
        self.export_page = ExportPage()
        self.export_controller = ExportController(self.export_page, self)
        logger.info("ExportPage 创建成功")

        # ---- 歌曲分类 ----
        self.classify_page = ClassifyPage()
        self.classify_direct_controller = ClassifyDirectController(self.classify_page, self, self.results)
        self.classify_match_controller = ClassifyMatchController(self.classify_page, self)
        logger.info("ClassifyPage 创建成功")

        # ---- 格式转换 ----
        self.convert_page = ConvertPage()
        self.kugou_convert_controller = KugouConvertController(self.convert_page, self)
        self.general_convert_controller = GeneralConvertController(self.convert_page, self)
        logger.info("ConvertPage 创建成功")

        # ---- 匹配诊断 ----
        self.diagnostic_page = DiagnosticPage()
        self.diagnostic_controller = DiagnosticController(self.diagnostic_page, self)
        logger.info("DiagnosticPage 创建成功")

        # ---- 分析导出 ----
        self.analysis_page = AnalysisPage()
        self.analysis_controller = AnalysisController(
            self.analysis_page,
            self,
            self.results,
            self.correct_data
        )
        logger.info("AnalysisPage 创建成功")

        # ---- 注册导航（使用 get_resource_path 适配图标路径） ----
        icon_dir = get_resource_path("ui/resources/icons")

        # self.addSubInterface(self.home_page, FIF.HOME, "首页")
        home_icon = QIcon(os.path.join(icon_dir, "icon_home.svg"))
        self.addSubInterface(self.home_page, home_icon, "首页")

        compare_icon = QIcon(os.path.join(icon_dir, "icon_compare.svg"))
        self.addSubInterface(self.compare_page, compare_icon, "歌单比对")

        export_icon = QIcon(os.path.join(icon_dir, "icon_export.svg"))
        self.addSubInterface(self.export_page, export_icon, "歌单导出")

        category_icon = QIcon(os.path.join(icon_dir, "icon_category.svg"))
        self.addSubInterface(self.classify_page, category_icon, "歌曲分类")

        convert_icon = QIcon(os.path.join(icon_dir, "icon_convert.svg"))
        self.addSubInterface(self.convert_page, convert_icon, "格式转换")

        diagnosis_icon = QIcon(os.path.join(icon_dir, "icon_diagnosis.svg"))
        self.addSubInterface(self.diagnostic_page, diagnosis_icon, "匹配诊断")

        analysis_icon = QIcon(os.path.join(icon_dir, "icon_analysis.svg"))
        self.addSubInterface(self.analysis_page, analysis_icon, "分析导出")

        logger.info("所有导航项注册完成")

    def _apply_nav_style(self):
        """从外部导入 QSS 常量，应用侧边栏样式"""
        setCustomStyleSheet(self.navigationInterface, NAV_LIGHT_QSS, NAV_LIGHT_QSS)

    # ============================================================
    # 酷狗播放控制
    # ============================================================

    def safe_toggle_kugou(self):
        """供控制器调用，发送媒体控制按键"""
        self.control_kugou_signal.emit()

    def _main_thread_toggle_kugou(self):
        """在主线程执行媒体控制按键"""
        try:
            import ctypes
            user32 = ctypes.windll.user32
            # VK_MEDIA_PLAY_PAUSE = 0xB3
            user32.keybd_event(0xB3, 0, 0, 0)
            user32.keybd_event(0xB3, 0, 2, 0)
            logger.info("发送媒体播放/暂停按键成功 (VK_MEDIA_PLAY_PAUSE)")
            return True
        except Exception as e:
            logger.error(f"控制酷狗失败：{str(e)}")
            return False

    # ============================================================
    # GitHub 链接
    # ============================================================

    def _on_github_clicked(self):
        """打开 GitHub 仓库页面"""
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        GITHUB_URL = "https://github.com/ClarisSazlra/MusicTool"
        QDesktopServices.openUrl(QUrl(GITHUB_URL))

    # ============================================================
    # 配置加载与保存
    # ============================================================

    def _load_config_to_ui(self):
        """从 config.yaml 加载配置到 UI"""
        from core.utils.config_loader import get_config
        cfg = get_config()
        kugou_path = cfg.get("kugou_exe_path", "")

        # 设置到 UI 输入框
        self.convert_page.edit_kugou_path.setText(kugou_path)

        # 如果有值且存在，更新到 helper（供控制器使用）
        if kugou_path and os.path.exists(kugou_path):
            if hasattr(self, 'kugou_convert_controller'):
                self.kugou_convert_controller.kugou_helper.kugou_exe = kugou_path

    def _save_config(self):
        """保存 UI 中的配置到 config.yaml"""
        from core.utils.config_loader import save_config, get_config
        kugou_path = self.convert_page.edit_kugou_path.text().strip()

        cfg = get_config()
        cfg["kugou_exe_path"] = kugou_path
        save_config(cfg)

    # ============================================================
    # 关闭事件
    # ============================================================

    def closeEvent(self, event):
        # 检查是否有正在下载的模型
        from core.download.model_downloader import ModelDownloadManager
        manager = ModelDownloadManager.instance()
        if manager.is_downloading():
            reply = QMessageBox.question(
                self,
                "确认退出",
                f"正在下载模型 {manager.current_model}，退出程序将取消下载。\n是否继续？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if reply != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            manager.cancel_download()

        # ... 原有关闭逻辑 ...
        self._save_config()
        logger.info("[日志] 保存配置，程序退出")
        event.accept()