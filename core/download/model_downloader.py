"""
ModelDownloadManager - 全局单例模型下载管理器

功能：
    1. 使用 QNetworkAccessManager 异步下载 Whisper 模型
    2. 使用 QSaveFile 原子写入临时文件，下载完成后重命名
    3. 支持 SHA256 校验（可选）
    4. 全局单例，状态统一管理
    5. 所有 UI 组件订阅同一套信号

优点：
    - Qt 原生异步，不阻塞 UI
    - 临时文件机制，彻底杜绝 0KB 空文件
    - 与 Whisper 官方路径完全对齐
"""

import os
import hashlib
from pathlib import Path

from PySide6.QtCore import QObject, QUrl, Signal, QSaveFile, QThread, QMutex, QMutexLocker, QIODevice
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply

from core.utils.logger_config import get_logger

logger = get_logger(__name__)


# ============================================================
# Whisper 官方模型配置（与 OpenAI 官方对齐）
# ============================================================
WHISPER_MODELS = {
    "base": {
        "url": "https://openaipublic.azureedge.net/main/whisper/models/ed3a0b6b1c0edf879ad9b11b1af5a0e6ab5db9205f891f668f8b0e6c6326e34e/base.pt",
        "sha256": "ed3a0b6b1c0edf879ad9b11b1af5a0e6ab5db9205f891f668f8b0e6c6326e34e",
        "size": 148 * 1024 * 1024,  # 约 148 MB
    },
    "small": {
        "url": "https://openaipublic.azureedge.net/main/whisper/models/9ecf779972d90ba49c06d968637d720dd632c55bbf19d441fb42bf17a411e794/small.pt",
        "sha256": "9ecf779972d90ba49c06d968637d720dd632c55bbf19d441fb42bf17a411e794",
        "size": 461 * 1024 * 1024,  # 约 461 MB
    },
}


class ModelDownloadWorker(QObject):
    """
    下载工作对象（运行在 QThread 子线程中）
    负责实际的网络请求和数据写入
    """
    # ---- 信号 ----
    progress = Signal(str, int, int)      # 模型名, 已接收字节, 总字节
    status = Signal(str, str)             # 模型名, 状态文字
    finished = Signal(str, str)           # 模型名, 文件路径
    error = Signal(str, str)              # 模型名, 错误信息

    def __init__(self, model_name: str, url: str, save_path: str):
        super().__init__()
        self.model_name = model_name
        self.url = url
        self.save_path = save_path
        self.temp_path = save_path + ".tmp"

        self.nam = None
        self.reply = None
        self.save_file = None
        self._is_cancelled = False

    @staticmethod
    def _get_cache_path(model_name: str) -> str:
        """获取模型缓存路径（与 Whisper 官方一致）"""
        cache_dir = Path.home() / ".cache" / "whisper"
        cache_dir.mkdir(parents=True, exist_ok=True)
        return str(cache_dir / f"{model_name}.pt")

    def start(self):
        """开始下载"""
        self._is_cancelled = False
        self._setup_network()

    def cancel(self):
        """取消下载"""
        self._is_cancelled = True
        if self.reply and self.reply.isRunning():
            self.reply.abort()
        self.status.emit(self.model_name, "已取消下载")

    def _setup_network(self):
        """设置网络请求"""
        self.nam = QNetworkAccessManager()

        # 创建请求
        request = QNetworkRequest(QUrl(self.url))
        request.setRawHeader(b"User-Agent", b"MusicTool/1.0")

        # 发送 GET 请求
        self.reply = self.nam.get(request)

        # 绑定信号
        self.reply.downloadProgress.connect(self._on_progress)
        self.reply.readyRead.connect(self._on_ready_read)
        self.reply.finished.connect(self._on_finished)
        self.reply.errorOccurred.connect(self._on_error)

        self.status.emit(self.model_name, "正在连接服务器...")

    def _on_progress(self, bytes_received: int, bytes_total: int):
        """进度更新（由 Qt 事件循环调度，不阻塞 UI）"""
        if bytes_total <= 0:
            return

        # 每 5% 更新一次，降低信号频率
        percent = int(bytes_received / bytes_total * 100)
        if not hasattr(self, '_last_percent'):
            self._last_percent = -1

        if percent - self._last_percent >= 5 or percent == 100:
            self._last_percent = percent
            self.progress.emit(self.model_name, bytes_received, bytes_total)
            mb_received = bytes_received / 1024 / 1024
            mb_total = bytes_total / 1024 / 1024
            self.status.emit(self.model_name, f"下载中: {mb_received:.1f}MB / {mb_total:.1f}MB")

    def _on_ready_read(self):
        """有数据到达时写入临时文件"""
        if self._is_cancelled or not self.reply:
            return

        if self.save_file is None:
            # 第一次收到数据时打开文件（避免 0KB 空文件）
            self.save_file = QSaveFile(self.temp_path)
            if not self.save_file.open(QIODevice.WriteOnly):
                self.error.emit(self.model_name, f"无法创建临时文件: {self.temp_path}")
                self.reply.abort()
                return

        data = self.reply.readAll()
        if self.save_file.write(data.data()) == -1:
            self.error.emit(self.model_name, "磁盘写入失败")
            self.reply.abort()

    def _on_finished(self):
        """下载完成回调"""
        # ---- 如果 reply 已被清理（例如取消时），直接返回 ----
        if self.reply is None:
            logger.debug("_on_finished: reply 为空，跳过处理")
            self._cleanup()
            return
        # ------------------------------------------------

        # ---- 如果已取消，跳过处理 ----
        if self._is_cancelled:
            logger.debug("_on_finished: 下载已被取消，跳过处理")
            self._cleanup()
            return
        # ------------------------------

        # 检查 HTTP 状态
        http_status = self.reply.attribute(QNetworkRequest.HttpStatusCodeAttribute)
        if http_status != 200:
            error_msg = f"HTTP 错误: {http_status}"
            logger.error(error_msg)
            self.error.emit(self.model_name, error_msg)
            self._cleanup()
            return

        # 提交临时文件（原子操作）
        if self.save_file:
            if not self.save_file.commit():
                self.error.emit(self.model_name, "文件提交失败")
                self._cleanup()
                return
            self.save_file = None

        # 重命名：移除 .tmp 后缀
        if os.path.exists(self.temp_path):
            os.replace(self.temp_path, self.save_path)

        # 校验文件大小
        if os.path.exists(self.save_path):
            file_size = os.path.getsize(self.save_path)
            expected_size = WHISPER_MODELS.get(self.model_name, {}).get("size", 0)
            if expected_size > 0 and abs(file_size - expected_size) > 10 * 1024 * 1024:
                self.error.emit(self.model_name,
                                f"文件不完整: {file_size / 1024 / 1024:.1f}MB vs 预期 {expected_size / 1024 / 1024:.1f}MB")
                os.remove(self.save_path)
                self._cleanup()
                return

        self.status.emit(self.model_name, "下载完成")
        self.finished.emit(self.model_name, self.save_path)
        self._cleanup()

    def _on_error(self, error_code):
        """
        下载出错回调
        参数: error_code 是 QNetworkReply.NetworkError 枚举值
        """
        # ---- 忽略取消错误（正常流程） ----
        if error_code == QNetworkReply.OperationCanceledError:
            logger.info(f"下载模型 {self.model_name} 已被取消")
            self._cleanup()
            return
        # ------------------------------------

        # 获取错误信息
        error_msg = self.reply.errorString() if self.reply else "未知错误"
        logger.error(f"下载模型 {self.model_name} 失败: {error_msg} (code: {error_code})")

        # 发射信号给外部（管理器和 UI）
        self.error.emit(self.model_name, f"网络错误: {error_msg}")
        self._cleanup()

    def _cleanup(self):
        """清理资源"""
        if self.reply:
            self.reply.deleteLater()
            self.reply = None
        if self.nam:
            self.nam.deleteLater()
            self.nam = None
        if self.save_file:
            self.save_file.cancelWriting()
            self.save_file = None


class ModelDownloadManager(QObject):
    """
    全局单例模型下载管理器
    统一管理所有模型的下载、校验、状态
    """

    # ---- 信号 ----
    progress = Signal(str, int, int)      # 模型名, 已接收字节, 总字节
    status = Signal(str, str)             # 模型名, 状态文字
    finished = Signal(str, str)           # 模型名, 文件路径
    error = Signal(str, str)              # 模型名, 错误信息

    _instance = None

    @classmethod
    def instance(cls):
        """获取单例实例"""
        if cls._instance is None:
            cls._instance = ModelDownloadManager()
        return cls._instance

    def __init__(self):
        super().__init__()
        self._thread = None
        self._worker = None
        self._current_model = None
        self._is_downloading = False

    def is_downloading(self) -> bool:
        """是否正在下载"""
        return self._is_downloading

    def current_model(self) -> str:
        """当前正在下载的模型名"""
        return self._current_model

    @staticmethod
    def get_cache_path(model_name: str) -> str:
        """获取模型缓存路径"""
        return ModelDownloadWorker._get_cache_path(model_name)

    @staticmethod
    def check_model_exists(model_name: str, strict: bool = True) -> bool:
        """
        检查模型是否存在且完整

        Args:
            model_name: 模型名（base / small）
            strict: 是否进行严格校验（SHA256）

        Returns:
            True: 模型存在且完整
            False: 模型不存在或不完整
        """
        if model_name not in WHISPER_MODELS:
            return False

        cache_path = ModelDownloadWorker._get_cache_path(model_name)

        # 1. 文件是否存在
        if not os.path.exists(cache_path):
            return False

        # 2. 文件大小校验
        file_size = os.path.getsize(cache_path)
        expected_size = WHISPER_MODELS[model_name]["size"]
        if abs(file_size - expected_size) > 10 * 1024 * 1024:
            logger.warning(f"模型 {model_name} 大小异常: {file_size / 1024 / 1024:.1f}MB vs 预期 {expected_size / 1024 / 1024:.1f}MB")
            return False

        # 3. 可选：SHA256 校验（需要计算时间）
        if strict:
            sha256 = _calc_file_sha256(cache_path)
            expected_sha256 = WHISPER_MODELS[model_name]["sha256"]
            if sha256 != expected_sha256:
                logger.warning(f"模型 {model_name} SHA256 校验失败")
                return False

        return True

    def start_download(self, model_name: str):
        """
        启动下载

        Args:
            model_name: 模型名（base / small）
        """
        if self._is_downloading:
            logger.warning(f"已有下载任务在进行中: {self._current_model}")
            return

        if model_name not in WHISPER_MODELS:
            self.error.emit(model_name, f"不支持的模型: {model_name}")
            return

        # 检查是否已存在
        if self.check_model_exists(model_name):
            cache_path = self.get_cache_path(model_name)
            self.finished.emit(model_name, cache_path)
            return

        # 准备下载
        self._current_model = model_name
        self._is_downloading = True

        model_info = WHISPER_MODELS[model_name]
        cache_path = self.get_cache_path(model_name)

        # 创建线程和 Worker
        self._thread = QThread()
        self._worker = ModelDownloadWorker(model_name, model_info["url"], cache_path)
        self._worker.moveToThread(self._thread)

        # 连接信号（从 Worker 转发到 Manager）
        self._worker.progress.connect(self.progress)
        self._worker.status.connect(self.status)
        self._worker.finished.connect(self._on_finished)
        self._worker.error.connect(self.error)

        # 线程生命周期
        self._thread.started.connect(self._worker.start)
        self._worker.finished.connect(self._cleanup_thread)
        self._worker.error.connect(self._cleanup_thread)

        self._thread.start()
        logger.info(f"开始下载模型: {model_name}")

    def cancel_download(self):
        """取消当前下载"""
        if self._worker:
            self._worker.cancel()
        # ---- 强制重置状态 ----
        self._is_downloading = False
        self._current_model = None
        # ------------------------
        self._cleanup_thread()

    def _on_finished(self, model_name: str, file_path: str):
        """下载完成（转发给外部）"""
        self._is_downloading = False
        self._current_model = None
        self.finished.emit(model_name, file_path)
        logger.info(f"模型 {model_name} 下载完成: {file_path}")

    def _cleanup_thread(self):
        """清理线程资源（幂等）"""
        if self._thread is None:
            return  # 已清理，跳过
        self._thread.quit()
        if not self._thread.wait(3000):
            self._thread.terminate()
        self._thread.deleteLater()
        self._thread = None
        self._worker = None
        # ---- 确保状态重置 ----
        # 注意：不在 _cleanup_thread 中重置 _is_downloading，由调用方控制
        # 但为了安全，如果调用时没有其他逻辑，可以在这里重置
        # 但是最好由 _on_error / cancel_download 来重置


def _calc_file_sha256(file_path: str) -> str:
    """计算文件 SHA256（用于严格校验）"""
    sha256 = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            sha256.update(chunk)
    return sha256.hexdigest()