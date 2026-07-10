import os
import sys

def get_project_base_dir():
    """返回项目根目录（兼容开发和打包环境）"""
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    else:
        # 当前文件在 core/utils/ 下，向上两级到项目根
        return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))