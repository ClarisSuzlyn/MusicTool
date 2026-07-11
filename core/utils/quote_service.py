"""
语录获取服务（使用 QNetworkAccessManager 异步获取，不阻塞主线程）
"""

import json
import random
from PySide6.QtCore import QObject, Signal, QUrl, QTimer
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply

from core.utils.config_loader import get_config
from core.utils.logger_config import get_logger

logger = get_logger(__name__)


class QuoteService(QObject):
    """语录获取服务（异步，不阻塞 UI）"""

    # 信号：语录内容, 出处
    quote_ready = Signal(str, str)

    def __init__(self):
        super().__init__()
        self._local_quotes = self._load_local_quotes()
        self._enable_online = self._load_enable_online()
        self._nam = QNetworkAccessManager()
        self._nam.finished.connect(self._on_reply)
        self._pending = False  # 是否有请求在进行中

        logger.info(f"联网语录: {'启用' if self._enable_online else '禁用'}，本地备用语句 {len(self._local_quotes)} 条")

    def _load_local_quotes(self) -> list:
        """从配置文件加载本地备用语句"""
        try:
            cfg = get_config()
            quotes = cfg.get("home_quotes", [])
            if quotes:
                return quotes
        except Exception as e:
            logger.warning(f"加载本地备用语句失败: {e}")

        # 默认备用语句
        return [
            "希望更好的明天",
            "音乐让生活更美好",
            "用心聆听每一首歌",
            "MusicTool 伴你左右",
            "整理音乐，整理心情"
        ]

    def _load_enable_online(self) -> bool:
        """加载是否启用联网获取"""
        try:
            cfg = get_config()
            return cfg.get("enable_online_quote", True)
        except Exception:
            return True

    def fetch_quote(self):
        """
        异步获取一条语录
        如果启用联网，尝试从网络获取；否则直接使用本地语句
        """
        # 如果禁用联网，直接返回本地语句
        if not self._enable_online:
            local_quote = random.choice(self._local_quotes)
            logger.info(f"联网语录已禁用，使用本地备用语句: {local_quote}")
            self.quote_ready.emit(local_quote, "")
            return

        # 避免重复请求
        if self._pending:
            logger.debug("已有语录请求正在进行，跳过")
            return

        self._pending = True
        try:
            url = QUrl("https://card.gudong.site/api/random-note")
            request = QNetworkRequest(url)
            request.setRawHeader(b"User-Agent", b"MusicTool/1.0")
            self._nam.get(request)
            logger.debug("已发送联网语录请求")
        except Exception as e:
            logger.warning(f"发送联网语录请求失败: {e}")
            self._pending = False
            # 降级到本地
            self._emit_local_quote()

    def _on_reply(self, reply):
        """网络请求完成回调"""
        self._pending = False

        # 检查错误
        if reply.error() != QNetworkReply.NoError:
            logger.warning(f"联网获取语录失败: {reply.errorString()}")
            reply.deleteLater()
            self._emit_local_quote()
            return

        # 读取数据
        try:
            data = reply.readAll().data()
            text = data.decode('utf-8')
            result = json.loads(text)

            content = result.get("content", "")
            source = result.get("source", "")

            if content:
                logger.info(f"联网获取语录成功: {content}")
                self.quote_ready.emit(content, source)
            else:
                logger.warning("联网获取语录返回内容为空")
                self._emit_local_quote()

        except json.JSONDecodeError as e:
            logger.warning(f"联网获取语录解析失败: {e}")
            self._emit_local_quote()
        except Exception as e:
            logger.warning(f"联网获取语录异常: {e}")
            self._emit_local_quote()
        finally:
            reply.deleteLater()

    def _emit_local_quote(self):
        """发射本地备用语句"""
        local_quote = random.choice(self._local_quotes)
        logger.info(f"使用本地备用语句: {local_quote}")
        self.quote_ready.emit(local_quote, "")

    def set_enable_online(self, enabled: bool):
        """动态设置是否启用联网"""
        self._enable_online = enabled
        logger.info(f"联网语录设置为: {'启用' if enabled else '禁用'}")