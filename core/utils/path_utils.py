import os
import sys


def get_project_base_dir():
    """返回项目根目录（兼容开发和打包环境）"""
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    else:
        # 当前文件在 core/utils/ 下，向上两级到项目根
        return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get_resource_path(relative_path: str) -> str:
    """
    获取资源的绝对路径，兼容开发环境和 PyInstaller 打包环境。

    查找优先级：
        1. exe 同级目录（用户手动复制，或开发环境）
        2. _internal/ 目录（打包进去的）

    Args:
        relative_path: 相对路径，如 "config.yaml" 或 "assets/images/home_bg1.png"

    Returns:
        资源的绝对路径
    """
    if getattr(sys, 'frozen', False):
        # ---- 打包环境 ----
        exe_dir = os.path.dirname(sys.executable)

        # 1. 先尝试 exe 同级目录
        exe_path = os.path.join(exe_dir, relative_path)
        if os.path.exists(exe_path):
            return exe_path

        # 2. 再从 _internal/ 找
        internal_path = os.path.join(sys._MEIPASS, relative_path)
        if os.path.exists(internal_path):
            return internal_path

        # 3. 如果都没找到，默认返回 _internal/ 路径（保持兼容）
        return internal_path
    else:
        # ---- 开发环境 ----
        # 当前文件在 core/utils/ 下，向上三级到项目根目录
        base_path = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return os.path.join(base_path, relative_path)

def normalize_path(path: str) -> str:
    """
    统一路径格式用于日志显示：将反斜杠转换为正斜杠
    注意：不影响实际路径功能，仅用于显示
    """
    if not path:
        return path
    return path.replace('\\', '/')