from PySide6.QtWidgets import QWidget
from PySide6.QtCore import Qt
from qfluentwidgets import InfoBar, InfoBarPosition, MessageBox


class FeedbackHelper:
    """全局统一消息提示、确认弹窗（同步）"""

    @staticmethod
    def show_success(parent: QWidget, msg: str, duration: int = 2000):
        InfoBar.success(
            title="成功",
            content=msg,
            orient=Qt.Horizontal,
            isClosable=True,
            position=InfoBarPosition.TOP_RIGHT,
            duration=duration,
            parent=parent
        )

    @staticmethod
    def show_warn(parent: QWidget, msg: str, duration: int = 2500):
        InfoBar.warning(
            title="警告",
            content=msg,
            orient=Qt.Horizontal,
            isClosable=True,
            position=InfoBarPosition.TOP_RIGHT,
            duration=duration,
            parent=parent
        )

    @staticmethod
    def show_error(parent: QWidget, msg: str, duration: int = 3000):
        InfoBar.error(
            title="失败",
            content=msg,
            orient=Qt.Horizontal,
            isClosable=True,
            position=InfoBarPosition.TOP_RIGHT,
            duration=duration,
            parent=parent
        )

    @staticmethod
    def show_confirm(parent: QWidget, title: str, content: str) -> bool:
        """同步确认弹窗，返回 True 确认 / False 取消"""
        msg_box = MessageBox(title, content, parent)
        msg_box.yesButton.setText("确认")
        msg_box.cancelButton.setText("取消")
        return msg_box.exec() == 1

        # ui/common/feedback_helper.py

        # ui/common/feedback_helper.py

    @staticmethod
    def show_info(parent: QWidget, msg: str, duration: int = 3500):
        """信息提示（顶部醒目的黄色通知条）"""
        InfoBar.warning(
            title="提示",
            content=msg,
            orient=Qt.Horizontal,
            isClosable=True,
            position=InfoBarPosition.TOP_RIGHT,
            duration=duration,
            parent=parent
        )