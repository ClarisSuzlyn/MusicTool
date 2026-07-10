import sys
import os
import logging

# ============================================================
# 1. 防御性环境变量（在导入任何 Qt 模块之前）
#    解决部分显卡驱动导致的闪退 / 黑屏 / 0xC000041D 错误
# ============================================================
os.environ["QT_QUICK_BACKEND"] = "software"
os.environ["QT_XCB_GL_INTEGRATION"] = "none"

# ============================================================
# 2. 添加 tools 目录到 PATH（让 whisper 能找到 ffmpeg.exe）
# ============================================================
current_dir = os.path.dirname(os.path.abspath(__file__))
tools_dir = os.path.join(current_dir, "tools")
if os.path.exists(tools_dir):
    os.environ["PATH"] = tools_dir + os.pathsep + os.environ.get("PATH", "")

# ============================================================
# 3. 高DPI适配（必须在导入 Qt 模块之前设置）
# ============================================================
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication

QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
    Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
)

# ============================================================
# 4. 导入项目统一日志系统
# ============================================================
from core.utils.logger_config import setup_logger, get_logger

logger = setup_logger(name="MusicTool", log_level=logging.DEBUG, console_level=logging.INFO)


# ============================================================
# 5. 全局异常钩子
# ============================================================
def exception_hook(exctype, value, traceback):
    logger.critical("程序发生未捕获的异常！", exc_info=(exctype, value, traceback))
    # 额外打印到控制台，方便开发调试
    print("\n" + "=" * 60)
    print("CRITICAL ERROR TRACEBACK:")
    import traceback as tb
    tb.print_exception(exctype, value, traceback)
    print("=" * 60 + "\n")
    sys.__excepthook__(exctype, value, traceback)


sys.excepthook = exception_hook

# ============================================================
# 6. 主入口
# ============================================================
if __name__ == "__main__":
    from PySide6.QtWidgets import QApplication
    from qfluentwidgets import setTheme, Theme

    current_dir = os.path.dirname(os.path.abspath(__file__)).replace('\\', '/')

    logger.info("=" * 60)
    logger.info("MusicTool 启动")
    logger.info(f"Python: {sys.version}")
    logger.info(f"当前工作目录: {current_dir}")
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