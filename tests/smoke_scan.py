"""诊断：确认 scan() 后台线程与 scanFinished 信号在 offscreen 下工作。"""
import sys
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from app.bridge import BridgeService
from app.config import Config

app = QApplication(sys.argv)
cfg = Config()
cfg.source_dir = r"G:\Download\xiaotumo_Collection"
bridge = BridgeService(config=cfg)

def on_progress(cur, total, msg):
    print(f"[progress] {cur}/{total} {msg}")

def on_finished():
    print("[scanFinished] 触发，mods =", len(bridge.get_mods()))
    app.quit()

bridge.scanProgress.connect(on_progress)
bridge.scanFinished.connect(on_finished)
print("开始后台扫描...")
bridge.scan()

QTimer.singleShot(15000, lambda: (print("超时未收到 scanFinished"), app.quit()))
sys.exit(app.exec())
