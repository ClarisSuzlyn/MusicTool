# 解耦后版本：只做组装，不内嵌组件类和样式
import os
from PySide6.QtWidgets import QWidget, QHBoxLayout, QSpacerItem, QSizePolicy
from PySide6.QtCore import Signal
from qfluentwidgets import FluentWindow, FluentIcon as FIF, setCustomStyleSheet

from core.utils.config_loader import logger
# ===== 外部导入：自定义组件 =====
from ui.widgets.side_avatar_card import SideAvatarCard
from ui.widgets.bottom_icon_btn import BottomIconBtn

# ===== 外部导入：样式常量 =====
from ui.style.qss_res import NAV_LIGHT_QSS
from PySide6.QtGui import QIcon
# ===== 外部导入：页面 =====
from ui.pages.home_page import HomePage
from ui.pages.export_page import ExportPage
from ui.pages.compare_page import ComparePage
from ui.pages.convert_page import ConvertPage
from ui.pages.analysis_page import AnalysisPage
from ui.pages.classify_page import ClassifyPage

from ui.pages.diagnostic_page import DiagnosticPage

from ui.controllers.compare_controller import CompareController
from ui.controllers.export_controller import ExportController
from ui.controllers.diagnostic_controller import DiagnosticController
from ui.controllers.kugou_convert_controller import KugouConvertController
from ui.controllers.general_convert_controller import GeneralConvertController
from ui.controllers.analysis_controller import AnalysisController
# ---- 歌曲分类页面 ----
from ui.controllers.classify_direct_controller import ClassifyDirectController
from ui.controllers.classify_match_controller import ClassifyMatchController


class MainWindow(FluentWindow):
    control_kugou_signal = Signal()  # ✅ 类属性
    def __init__(self):
        super().__init__()
        self.kugou_is_playing = None
        self._init_window_base()
        self._init_sidebar_layout()

        # ===== 初始化分类结果存储（供分析导出使用） =====
        self.results = {}  # 存储分类结果（模式3/模式4等）
        self.correct_data = {}  # 存储正确分类数据
        # 在 _init_pages 中
        self.classify_page = ClassifyPage()

        self._init_pages()
        self._load_config_to_ui()  # ← 新增
        self._apply_nav_style()
        self.switchTo(self.home_page)
        # 在 __init__ 中（确保有此行）
        self.control_kugou_signal.connect(self._main_thread_toggle_kugou)

    def _init_window_base(self):
        """窗口基础参数：标题、图标、尺寸、居中"""
        self.setWindowTitle("MusicTool")
        self.setWindowIcon(FIF.MUSIC.icon())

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
        """侧边栏布局（顺序完全保留原样，只把内嵌类改为外部导入）"""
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

        # ===== 1. 顶部头像卡片（从 widgets 导入） =====
        self.avatar_card = SideAvatarCard()
        vlayout.insertWidget(0, self.avatar_card)

        # ===== 2. 底部按钮容器 =====
        bottom_wrap = QWidget()
        blay = QHBoxLayout(bottom_wrap)
        blay.setContentsMargins(12, 0, 12, 16)
        blay.setSpacing(12)
        blay.addStretch()
        blay.addWidget(BottomIconBtn(FIF.GITHUB, "访问项目Github仓库"))
        blay.addWidget(BottomIconBtn(FIF.HEART, "作者赞赏支持"))
        blay.addStretch()
        vlayout.addWidget(bottom_wrap)

        # ===== 3. 弹性占位（固定在最后，保证导航不下坠） =====
        spacer = QSpacerItem(1, 1, QSizePolicy.Minimum, QSizePolicy.Expanding)
        vlayout.addSpacerItem(spacer)

    def _init_pages(self):
        """创建页面并注册导航"""
        # 首页
        self.home_page = HomePage()

        # 歌单比对页面
        self.compare_page = ComparePage()
        # ===== 歌单比对控制器 =====
        self.compare_controller = CompareController(self.compare_page, self)
        logger.info("ComparePage 创建成功")
        # ===== 歌单导出页面 =====
        self.export_page = ExportPage()  # ← 先创建页面实例
        self.export_controller = ExportController(self.export_page, self)  # ← 再创建控制器
        logger.info("ExportPage 创建成功")
        # ===== 歌曲分类页面 =====
        self.classify_page = ClassifyPage()
        self.classify_direct_controller = ClassifyDirectController(self.classify_page, self, self.results)
        self.classify_match_controller = ClassifyMatchController(self.classify_page, self)
        logger.info("ClassifyPage 创建成功")
        # ===== 格式转换页面 =====
        self.convert_page = ConvertPage()
        self.kugou_convert_controller = KugouConvertController(self.convert_page, self)
        self.general_convert_controller = GeneralConvertController(self.convert_page, self)
        logger.info("ConvertPage 创建成功")
        # ===== 匹配诊断页面 =====
        self.diagnostic_page = DiagnosticPage()
        self.diagnostic_controller = DiagnosticController(self.diagnostic_page, self)
        logger.info("DiagnosticPage 创建成功")
        # ===== 分析导出页面 =====
        self.analysis_page = AnalysisPage()
        self.analysis_controller = AnalysisController(
            self.analysis_page,
            self,
            self.results,
            self.correct_data
        )
        logger.info("AnalysisPage 创建成功")
        # =========================

        # 注册导航
        # self.addSubInterface(self.home_page, FIF.HOME, "首页")
        # self.addSubInterface(self.compare_page, FIF.FOLDER, "歌单比对")
        # self.addSubInterface(self.export_page, FIF.APPLICATION, "歌单导出")
        # self.addSubInterface(self.classify_page, FIF.MUSIC, "歌曲分类")
        # self.addSubInterface(self.convert_page, FIF.SETTING, "格式转换")
        # self.addSubInterface(self.diagnostic_page, FIF.SEARCH, "匹配诊断")
        # self.addSubInterface(self.analysis_page, FIF.SEARCH, "分析导出")
        self.addSubInterface(self.home_page, FIF.HOME, "首页")  # 首页可保留 FluentIcon 或也替换
        self.addSubInterface(self.compare_page, QIcon("ui/resources/icons/icon_compare.svg"), "歌单比对")
        self.addSubInterface(self.export_page, QIcon("ui/resources/icons/icon_export.svg"), "歌单导出")
        self.addSubInterface(self.classify_page, QIcon("ui/resources/icons/icon_category.svg"), "歌曲分类")
        self.addSubInterface(self.convert_page, QIcon("ui/resources/icons/icon_convert.svg"), "格式转换")
        self.addSubInterface(self.diagnostic_page, QIcon("ui/resources/icons/icon_diagnosis.svg"), "匹配诊断")
        self.addSubInterface(self.analysis_page, QIcon("ui/resources/icons/icon_analysis.svg"), "分析导出")

        # 打印导航栏当前项数
        # 正确统计方式，拿到真实添加的页面数量
        # 注意：这里不能用 findChildren(QPushButton) 统计导航项，改用其他方式
        # 我们可以统计 navigationInterface 下的子控件数量
        from PySide6.QtWidgets import QPushButton
        nav_buttons = self.navigationInterface.findChildren(QPushButton)
        logger.info(f"导航栏按钮数量: {len(nav_buttons)}")
    # ============================================================
    # 歌单比对相关（原功能完整迁移，弹窗改用 FeedbackHelper）
    # ============================================================


    # =======================歌手转换  播放相关 ============================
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

    def safe_toggle_kugou(self):
        """供控制器调用，发送媒体控制按键"""
        self.control_kugou_signal.emit()

    def _load_config_to_ui(self):
        """从 config.yaml 加载配置到 UI"""
        from core.utils.config_loader import get_config
        cfg = get_config()
        kugou_path = cfg.get("kugou_exe_path", "")

        # 设置到 UI 输入框
        self.convert_page.edit_kugou_path.setText(kugou_path)

        # 如果有值且存在，更新到 helper（供控制器使用）
        if kugou_path and os.path.exists(kugou_path):
            # 如果控制器已初始化，可以更新其 helper
            if hasattr(self, 'kugou_convert_controller'):
                self.kugou_convert_controller.kugou_helper.kugou_exe = kugou_path
    # ==============================================================================

    def _save_config(self):
        """保存 UI 中的配置到 config.yaml"""
        from core.utils.config_loader import save_config
        kugou_path = self.convert_page.edit_kugou_path.text().strip()

        # 读取现有配置，更新 kugou_exe_path
        from core.utils.config_loader import get_config
        cfg = get_config()
        cfg["kugou_exe_path"] = kugou_path

        # 保存
        save_config(cfg)

    def closeEvent(self, event):
        self._save_config()
        logger.info("[日志] 保存配置，程序退出")
        event.accept()

    def _apply_nav_style(self):
        """从外部导入 QSS 常量，应用侧边栏样式"""
        setCustomStyleSheet(self.navigationInterface, NAV_LIGHT_QSS, NAV_LIGHT_QSS)