"""阶段 3 最终验收：纯 bridge.py（250ms 方案），MainWindow 端到端。"""
import sys
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from main import MainWindow
from app.bridge import BridgeService
from app.config import Config

app = QApplication(sys.argv)
cfg = Config(); cfg.source_dir = r"G:\Download\xiaotumo_Collection"
bridge = BridgeService(config=cfg)
w = MainWindow(bridge); w.show()

def read_status():
    def cb(text):
        print("页面状态文本:", repr(text))
        ok = text.startswith("扫描完成，mods=16")
        print("MainWindow 端到端:", "OK" if ok else "FAIL")
        app.quit()
    w.web.page().runJavaScript("document.getElementById('status').textContent", cb)

QTimer.singleShot(7000, read_status)
QTimer.singleShot(20000, lambda: (print("超时"), app.quit()))
sys.exit(app.exec())