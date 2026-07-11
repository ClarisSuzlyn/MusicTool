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
    开发环境：返回项目根目录下的相对路径
    打包环境：返回 sys._MEIPASS 临时目录下的路径
    """
    if getattr(sys, 'frozen', False):
        base_path = sys._MEIPASS
    else:
        # 开发环境：当前文件在 core/utils/ 下，向上三级到项目根目录
        base_path = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base_path, relative_path)