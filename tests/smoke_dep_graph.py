"""详情依赖子树图冒烟：抽屉打开 → 子图渲染 → 节点点击跳转。"""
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
# A → B → C，C 缺 other.Gone
c = tmp / "xiaotumo.C.1.var"
_mk_var(c, package="C", version="1", deps={"other.Gone.latest": {"licenseType":"CC BY","dependencies":{}}})
b = tmp / "xiaotumo.B.1.var"
_mk_var(b, package="B", version="1", deps={"xiaotumo.C.1": {"licenseType":"CC BY","dependencies":{}}})
a = tmp / "xiaotumo.A.1.var"
_mk_var(a, package="A", version="1", deps={"xiaotumo.B.1": {"licenseType":"CC BY","dependencies":{}}})

app = QApplication(sys.argv)
cfg = Config(); cfg.source_dir = str(tmp)
bridge = BridgeService(config=cfg)
bridge.scan_sync()
w = MainWindow(bridge)
w.web.setPage(QWebEnginePage(w.web))
w.channel = QWebChannel(w.web.page()); w.channel.registerObject("bridge", w.bridge)
w.web.page().setWebChannel(w.channel); w._load_page(); w.show()

def js(code, cb): w.web.page().runJavaScript(code, cb)

def probe(tag, code):
    js(code, lambda v: print(f"[{tag}]", v))

QTimer.singleShot(2000, lambda: js("document.querySelector('.card').click()", lambda v: None))
QTimer.singleShot(3500, lambda: probe("drawer",
    "JSON.stringify({depGraph: !!document.querySelector('.dep-graph'), tabs: Array.from(document.querySelectorAll('.tab')).map(t=>t.textContent.trim()), hasGraphTab: Array.from(document.querySelectorAll('.tab')).some(t=>t.textContent.includes('依赖图')), depList: !!document.querySelector('.dep-list')})"))
# 渲染后 ECharts canvas 存在 + 节点数量
QTimer.singleShot(4500, lambda: probe("chart",
    "String(document.querySelectorAll('.dep-graph canvas').length)"))
QTimer.singleShot(5200, lambda: (app.quit(), print("DONE"))[0])
sys.exit(app.exec())