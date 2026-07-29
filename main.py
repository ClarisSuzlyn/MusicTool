import sys
import os
import logging
# ============================================================
# 0. 打包环境兼容性补丁（必须在导入任何库之前）
# ============================================================
if getattr(sys, 'frozen', False):
    # 1. 禁用 tqdm 进度条
    os.environ["TQDM_DISABLE"] = "1"
    # 2. 补丁 sys.stdout/sys.stderr（防止 tqdm 写入 None）
    if sys.stdout is None:
        sys.stdout = open(os.devnull, 'w')
    if sys.stderr is None:
        sys.stderr = open(os.devnull, 'w')
    # 3. 禁用 tokenizers 并行，避免多线程问题
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
# ============================================================
# ============================================================
# 1. 资源路径适配函数（必须放在最前面）
# ============================================================
def get_resource_path(relative_path: str) -> str:
    """
    获取资源的绝对路径，兼容开发环境和 PyInstaller 打包环境。
    查找优先级：
        1. exe 同级目录（用户手动复制）
        2. _internal/ 目录（打包进去的）
        3. 开发环境项目根目录
    """
    if getattr(sys, 'frozen', False):
        # ---- 打包环境 ----
        # 1. 先尝试 exe 同级目录
        exe_dir = os.path.dirname(sys.executable)
        exe_path = os.path.join(exe_dir, relative_path)
        if os.path.exists(exe_path):
            return exe_path
        # 2. 再从 _internal/ 找
        return os.path.join(sys._MEIPASS, relative_path)
    else:
        # ---- 开发环境 ----
        base_path = os.path.dirname(os.path.abspath(__file__))
        return os.path.join(base_path, relative_path)

# ============================================================
# 2. 防御性环境变量（在导入任何 Qt 模块之前）
#    解决部分显卡驱动导致的闪退 / 黑屏 / 0xC000041D 错误
# ============================================================
os.environ["QT_QUICK_BACKEND"] = "software"
os.environ["QT_XCB_GL_INTEGRATION"] = "none"

# ============================================================
# 2.5 打包环境：设置临时目录（解决 Whisper 转录写入问题）
# ============================================================
# ---- 打包环境：禁用 tqdm 进度条 ----
if getattr(sys, 'frozen', False):
    os.environ["TQDM_DISABLE"] = "1"
    # 同时补丁 sys.stdout，防止其他库的类似问题
    if sys.stdout is None:
        sys.stdout = open(os.devnull, 'w')
    if sys.stderr is None:
        sys.stderr = open(os.devnull, 'w')
if getattr(sys, 'frozen', False):
    import tempfile
    import os
    # 使用用户目录下的临时缓存
    user_temp = os.path.join(os.path.expanduser("~"), "AppData", "Local", "MusicTool", "Temp")
    os.makedirs(user_temp, exist_ok=True)
    os.environ["TMPDIR"] = user_temp
    os.environ["TEMP"] = user_temp
    os.environ["TMP"] = user_temp
    os.environ["WHISPER_CACHE_DIR"] = user_temp
    # 打印日志（使用 print 因为日志系统可能尚未初始化）
    print(f"[启动] 临时目录已设置: {user_temp}")
else:
    print("[启动] 开发环境，临时目录使用系统默认")
# ============================================================

# ============================================================
# 3. 添加 tools 目录到 PATH（让 whisper 能找到 ffmpeg.exe）
# ============================================================

# 使用 get_resource_path 获取 tools 目录（优先查 exe 同级）
tools_dir = get_resource_path("tools")
if os.path.exists(tools_dir) and tools_dir not in os.environ.get("PATH", ""):
    os.environ["PATH"] = tools_dir + os.pathsep + os.environ.get("PATH", "")
    print(f"[PATH] 已添加: {tools_dir}")

# 同时添加 kugo_convert/tools 目录（解密工具自带的 ffmpeg）
kugo_ffmpeg_dir = get_resource_path("tools/kugo_convert/tools")
if os.path.exists(kugo_ffmpeg_dir) and kugo_ffmpeg_dir not in os.environ.get("PATH", ""):
    os.environ["PATH"] = kugo_ffmpeg_dir + os.pathsep + os.environ.get("PATH", "")
    print(f"[PATH] 已添加: {kugo_ffmpeg_dir}")

# 如果都找不到，尝试从当前目录查找（开发环境 fallback）
if not os.path.exists(tools_dir):
    fallback_tools = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools")
    if os.path.exists(fallback_tools) and fallback_tools not in os.environ.get("PATH", ""):
        os.environ["PATH"] = fallback_tools + os.pathsep + os.environ.get("PATH", "")
        print(f"[PATH] 已添加(备选): {fallback_tools}")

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