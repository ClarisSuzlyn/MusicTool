"""
logger_config.py - 日志配置模块
用于统一管理 MusicTool 的日志输出
"""

import os
import sys
import logging
from logging.handlers import RotatingFileHandler
from datetime import datetime


# ============================================================
# 1. 确定日志存储路径
# ============================================================

def get_log_dir():
    """获取日志存储目录"""
    local_logs = os.path.join(os.getcwd(), 'logs')
    if getattr(sys, 'frozen', False):
        home = os.path.expanduser('~')
        if sys.platform == 'win32':
            base = os.getenv('APPDATA', os.path.join(home, 'AppData', 'Roaming'))
            log_dir = os.path.join(base, 'MusicTool', 'logs')
        elif sys.platform == 'darwin':
            log_dir = os.path.join(home, 'Library', 'Logs', 'MusicTool')
        else:
            log_dir = os.path.join(home, '.local', 'share', 'MusicTool', 'logs')
    else:
        log_dir = local_logs
    os.makedirs(log_dir, exist_ok=True)
    return log_dir


# ============================================================
# 2. 配置根日志器（关键修改：将 Handler 添加到根 Logger）
# ============================================================

def setup_logger(name='MusicTool', log_level=logging.DEBUG, console_level=logging.INFO):
    """
    初始化日志系统，将 Handler 添加到根 Logger（''），
    所有子 Logger 的日志自动传播到根 Logger，由这里的 Handler 输出。
    - name: 仅用于标识，实际不用于获取 Logger（保留兼容性）
    - log_level: 文件记录级别
    - console_level: 控制台显示级别
    """
    # 获取根 Logger（所有子 Logger 的最终接收者）
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)

    # 避免重复添加 Handler（防止多次初始化）
    if root_logger.handlers:
        return root_logger

    # ---- 文件日志格式（详细：完整日期 + 模块名） ----
    detailed_formatter = logging.Formatter(
        '[%(asctime)s][%(levelname)s] %(name)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )

    # ---- 控制台日志格式（简略：仅时间 + 消息，无模块名） ----
    simple_formatter = logging.Formatter(
        '[%(asctime)s][%(levelname)s] %(message)s',
        datefmt='%H:%M:%S'
    )

    # ---- 文件 Handler（完整记录） ----
    log_dir = get_log_dir()
    today = datetime.now().strftime('%Y-%m-%d')
    log_file_path = os.path.join(log_dir, f'{today}.log')

    file_handler = RotatingFileHandler(
        log_file_path,
        maxBytes=10 * 1024 * 1024,
        backupCount=5,
        encoding='utf-8'
    )
    file_handler.setLevel(log_level)
    file_handler.setFormatter(detailed_formatter)

    # ---- 控制台 Handler（简略显示） ----
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(console_level)
    console_handler.setFormatter(simple_formatter)   # 使用简略格式

    # ---- 将 Handler 添加到根 Logger ----
    root_logger.addHandler(file_handler)
    root_logger.addHandler(console_handler)

    # ---- 记录启动信息（使用根 Logger） ----
    # 统一日志文件路径为正斜杠
    log_file_path_normalized = log_file_path.replace('\\', '/')
    root_logger.info('=' * 60)
    root_logger.info(f'MusicTool 日志系统初始化完成 (根 Logger)')
    root_logger.info(f'日志文件路径: {log_file_path_normalized}')
    root_logger.info(
        f'当前日志级别: 文件={logging.getLevelName(log_level)}, 控制台={logging.getLevelName(console_level)}')
    root_logger.info('=' * 60)

    return root_logger


# ============================================================
# 3. 快速获取日志器（供其他模块使用）
# ============================================================

def get_logger(name=None):
    """
    获取日志器实例，若根日志器未初始化则自动初始化
    子日志器完全继承根日志器的配置（Handler、级别），同时保留自己的名称
    """
    # 获取根日志器（如果未初始化则自动初始化）
    root_logger = logging.getLogger()
    if not root_logger.handlers:
        setup_logger(name='MusicTool')

    # 如果没有指定名称，直接返回根日志器
    if name is None:
        return root_logger

    # 创建子日志器
    logger = logging.getLogger(name)

    # 关键修复1：确保日志传播到根日志器
    logger.propagate = True

    # 关键修复2：如果子日志器没有设置级别，继承根日志器的级别
    if logger.level == 0:
        logger.setLevel(root_logger.level)

    # 关键修复3：清除子日志器自己的 Handler（如果有），避免重复输出
    # 子日志器应该完全依赖根日志器的 Handler
    if logger.handlers:
        logger.handlers.clear()

    return logger


# ============================================================
# 4. 便捷函数（兼容旧代码）
# ============================================================

_default_logger = None

def log_info(msg):
    global _default_logger
    if _default_logger is None:
        _default_logger = setup_logger()
    _default_logger.info(msg)

def log_debug(msg):
    global _default_logger
    if _default_logger is None:
        _default_logger = setup_logger()
    _default_logger.debug(msg)

def log_warning(msg):
    global _default_logger
    if _default_logger is None:
        _default_logger = setup_logger()
    _default_logger.warning(msg)

def log_error(msg):
    global _default_logger
    if _default_logger is None:
        _default_logger = setup_logger()
    _default_logger.error(msg)