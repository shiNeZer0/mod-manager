"""文件夹导航冒烟：面包屑、进入/返回、文件夹+MOD 混合、空目录。"""
import sys, tempfile
from pathlib import Path
from PySide6.QtCore import QTimer
from PySide6.QtWebEngineCore import QWebEnginePage
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWidgets import QApplication
from PySide6.QtWebEngineWidgets import QWebEngineView
import resources_rc
from main import MainWindow
from app.bridge import BridgeService
from app.config import Config

tmp = Path(tempfile.mkdtemp())
from tests.test_bridge import _mk_var
_mk_var(tmp / "rootmod.1.var", package="RootMod", version="1")
sub = tmp / "sub"; sub.mkdir()
_mk_var(sub / "b.var", package="B", version="1")
deep = sub / "deep"; deep.mkdir()
_mk_var(deep / "c.var", package="C", version="1")
empty = tmp / "empty"; empty.mkdir()

app = QApplication(sys.argv)
cfg = Config(); cfg.source_dir = str(tmp)
bridge = BridgeService(config=cfg)
bridge.scan_sync()
w = MainWindow(bridge)
w.web.setPage(QWebEnginePage(w.web))
w.channel = QWebChannel(w.web.page()); w.channel.registerObject("bridge", w.bridge)
w.web.page().setWebChannel(w.channel); w._load_page(); w.show()

def js(code, cb): w.web.page().runJavaScript(code, cb)

QTimer.singleShot(2000, lambda: js(
    "JSON.stringify({folders: Array.from(document.querySelectorAll('.folder-card .card-name')).map(e=>e.textContent.trim()), "
    + "mods: Array.from(document.querySelectorAll('.card-grid:not(.folder-grid) .card-name')).map(e=>e.textContent.trim()), "
    +     "crumbs: Array.from(document.querySelectorAll('.view-tabs .crumb')).map(e=>e.textContent.trim()), "
    + "inTabs: !!document.querySelector('.view-tabs .crumbs'), "
    + "upDisabled: document.querySelector('.view-tabs .btn-sm').disabled})",
    lambda v: print("[root]", v)))
# 进入 sub
QTimer.singleShot(2800, lambda: js("Array.from(document.querySelectorAll('.folder-card')).find(c=>c.textContent.includes('sub')).click()", lambda v: None))
QTimer.singleShot(3800, lambda: js(
    "JSON.stringify({folders: Array.from(document.querySelectorAll('.folder-card .card-name')).map(e=>e.textContent.trim()), "
    + "mods: Array.from(document.querySelectorAll('.card-grid:not(.folder-grid) .card-name')).map(e=>e.textContent.trim()), "
    +     "crumbs: Array.from(document.querySelectorAll('.view-tabs .crumb')).map(e=>e.textContent.trim())})",
    lambda v: print("[sub]", v)))
# 点 MOD 卡片（保持原逻辑打开详情）
QTimer.singleShot(4500, lambda: js("document.querySelector('.card-grid:not(.folder-grid) .card').click()", lambda v: None))
QTimer.singleShot(5500, lambda: js(
    "JSON.stringify({drawer: !!document.querySelector('.drawer'), drawerTitle: (document.querySelector('.drawer-head h2')||{}).textContent||''})",
    lambda v: print("[detail]", v)))
QTimer.singleShot(6500, lambda: (app.quit(), print("DONE"))[0])
sys.exit(app.exec())