import sys
import os
import logging

# ============================================================
# 1. 资源路径适配函数（必须放在最前面）
# ============================================================
def get_resource_path(relative_path: str) -> str:
    """
    获取资源的绝对路径，兼容开发环境和 PyInstaller 打包环境。
    开发环境：返回项目根目录下的相对路径
    打包环境：返回 sys._MEIPASS 临时目录下的路径
    """
    if getattr(sys, 'frozen', False):
        # 打包后：资源在 sys._MEIPASS 目录下
        base_path = sys._MEIPASS
    else:
        # 开发环境：使用当前文件所在目录
        base_path = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_path, relative_path)


# ============================================================
# 2. 防御性环境变量（在导入任何 Qt 模块之前）
#    解决部分显卡驱动导致的闪退 / 黑屏 / 0xC000041D 错误
# ============================================================
os.environ["QT_QUICK_BACKEND"] = "software"
os.environ["QT_XCB_GL_INTEGRATION"] = "none"

# ============================================================
# 3. 添加 tools 目录到 PATH（让 whisper 能找到 ffmpeg.exe）
# ============================================================
current_dir = os.path.dirname(os.path.abspath(__file__))

# 使用 get_resource_path 获取 tools 目录（适配打包环境）
tools_dir = get_resource_path("tools")
if os.path.exists(tools_dir):
    os.environ["PATH"] = tools_dir + os.pathsep + os.environ.get("PATH", "")
    # 同时将 tools 目录下的子目录也加入 PATH（如 kugo_convert/tools）
    kugo_ffmpeg_dir = os.path.join(tools_dir, "kugo_convert", "tools")
    if os.path.exists(kugo_ffmpeg_dir):
        os.environ["PATH"] = kugo_ffmpeg_dir + os.pathsep + os.environ.get("PATH", "")
else:
    # 如果 tools 目录不存在，尝试从当前目录查找（开发环境 fallback）
    fallback_tools = os.path.join(current_dir, "tools")
    if os.path.exists(fallback_tools):
        os.environ["PATH"] = fallback_tools + os.pathsep + os.environ.get("PATH", "")

# ============================================================
# 4. 高DPI适配（必须在导入 Qt 模块之前设置）
# ============================================================
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication

QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
    Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
)

# ============================================================
# 5. 导入项目统一日志系统
# ============================================================
from core.utils.logger_config import setup_logger, get_logger

logger = setup_logger(name="MusicTool", log_level=logging.DEBUG, console_level=logging.INFO)


# ============================================================
# 6. 全局异常钩子
# ============================================================
def exception_hook(exctype, value, traceback):
    logger.critical("程序发生未捕获的异常！", exc_info=(exctype, value, traceback))
    print("\n" + "=" * 60)
    print("CRITICAL ERROR TRACEBACK:")
    import traceback as tb
    tb.print_exception(exctype, value, traceback)
    print("=" * 60 + "\n")
    sys.__excepthook__(exctype, value, traceback)


sys.excepthook = exception_hook

# ============================================================
# 7. 主入口
# ============================================================
if __name__ == "__main__":
    from PySide6.QtWidgets import QApplication
    from qfluentwidgets import setTheme, Theme

    current_dir = os.path.dirname(os.path.abspath(__file__)).replace('\\', '/')
    resource_dir = get_resource_path("")

    logger.info("=" * 60)
    logger.info("MusicTool 启动")
    logger.info(f"Python: {sys.version}")
    logger.info(f"当前工作目录: {current_dir}")
    logger.info(f"资源根目录: {resource_dir}")
    if getattr(sys, 'frozen', False):
        logger.info(f"打包环境: 是 (sys._MEIPASS={sys._MEIPASS})")
    else:
        logger.info(f"打包环境: 否 (开发模式)")
    logger.info("=" * 60)

    app = None
    try:
        # ---- 步骤1：创建应用 ----
        app = QApplication(sys.argv)
        logger.info("QApplication 创建成功")

        # ---- 步骤2：加载全局样式 ----
        try:
            from ui.style.qss_res import GLOBAL_COMMON_QSS
            app.setStyleSheet(GLOBAL_COMMON_QSS)
            logger.info("全局样式加载成功")
        except Exception as e:
            logger.warning(f"全局样式加载失败: {e}")

        # ---- 步骤3：设置 Fluent 主题 ----
        setTheme(Theme.LIGHT)
        logger.info("Fluent 主题设置为浅色")

        # ---- 步骤4：创建主窗口 ----
        from ui.view.main_window import MainWindow

        logger.info("正在实例化 MainWindow...")
        window = MainWindow()
        logger.info("MainWindow 实例化成功")

        # ---- 步骤5：显示窗口 ----
        window.show()
        logger.info("主窗口已显示")

        # ---- 步骤6：进入事件循环 ----
        exit_code = app.exec()
        logger.info(f"程序正常退出，退出码: {exit_code}")
        sys.exit(exit_code)

    except Exception as e:
        logger.critical(f"启动过程中发生异常: {e}", exc_info=True)
        print(f"\n[ERROR] {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)