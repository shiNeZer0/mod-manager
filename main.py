"""VAM Mod 管理器入口：单实例锁、全局异常捕获、主窗口。

主窗口 = QWebEngineView（加载 qrc 内嵌的 web/index.html）+ QWebChannel 注册 BridgeService。
当前阶段 web/index.html 尚未实现，先以占位页面验证启动链路。
"""

import os
import sys
import traceback
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QIcon
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QMainWindow

from app.bridge import BridgeService
from app.config import get_config_path

# 注册 qrc 内嵌资源（web 前端静态文件）
import resources_rc  # noqa: F401


def _install_excepthook() -> None:
    """全局异常钩子：未捕获异常写入 crash log。"""
    log_dir = get_config_path().parent / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    def hook(exc_type, exc_value, exc_tb):
        msg = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        log_file = log_dir / f"crash_{stamp}.log"
        log_file.write_text(msg, encoding="utf-8")
        print(msg, file=sys.stderr)

    sys.excepthook = hook


class MainWindow(QMainWindow):
    def __init__(self, bridge: BridgeService):
        super().__init__()
        self.bridge = bridge
        self.setWindowTitle("VAM Mod 管理器")
        self.resize(1280, 800)

        self.web = QWebEngineView(self)
        self.setCentralWidget(self.web)

        # QWebChannel 注册桥接对象
        self.channel = QWebChannel(self.web.page())
        self.channel.registerObject("bridge", bridge)
        self.web.page().setWebChannel(self.channel)

        self._load_page()

    def _load_page(self) -> None:
        """加载前端页面（qrc 内嵌的 web/index.html）。"""
        self.web.load(QUrl("qrc:/web/index.html"))


def main() -> int:
    _install_excepthook()

    app = QApplication(sys.argv)
    app.setApplicationName("VAM Mod 管理器")
    app.setOrganizationName("vam-mod-manager")

    # 单实例锁：lock 必须在进程生命周期内保持存活，防止 GC 释放锁
    from PySide6.QtCore import QLockFile

    lock_path = get_config_path().parent / "vam-mod-manager.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(lock_path))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        print("VAM Mod 管理器已在运行", file=sys.stderr)
        return 1
    global _instance_lock
    _instance_lock = lock  # 持有引用直到进程退出

    # 应用图标（qrc 内嵌的多尺寸 ICO，窗口标题栏与任务栏均生效）
    app.setWindowIcon(QIcon(":/icon/logo.ico"))

    bridge = BridgeService()
    window = MainWindow(bridge)
    window.show()
    return app.exec()


_instance_lock = None


if __name__ == "__main__":
    raise SystemExit(main())