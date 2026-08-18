"""统计页作者占比冒烟：>5 单独扇区，≤5 归「其他」。"""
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
# 作者 big：6 个（>5）→ 独立扇区；小作者若干：每个 ≤5 → 归「其他」
for i in range(6):
    _mk_var(tmp / f"big.Pkg{i}.1.var", creator="big", package=f"Pkg{i}", version="1")
_mk_var(tmp / "a1.P1.1.var", creator="a1", package="P1", version="1")
_mk_var(tmp / "a2.P1.1.var", creator="a2", package="P1", version="1")
_mk_var(tmp / "a3.P1.1.var", creator="a3", package="P1", version="1")

app = QApplication(sys.argv)
cfg = Config(); cfg.source_dir = str(tmp)
bridge = BridgeService(config=cfg)
bridge.scan_sync()
w = MainWindow(bridge)
w.web.setPage(QWebEnginePage(w.web))
w.channel = QWebChannel(w.web.page()); w.channel.registerObject("bridge", w.bridge)
w.web.page().setWebChannel(w.channel); w._load_page(); w.show()

def js(code, cb): w.web.page().runJavaScript(code, cb)

# 读第三个饼图数据
QTimer.singleShot(2000, lambda: js("Array.from(document.querySelectorAll('.tab')).find(t=>t.textContent.includes('统计')).click()", lambda v: None))
QTimer.singleShot(3800, lambda: js(
    "JSON.stringify({titles: Array.from(document.querySelectorAll('.chart-box h3')).map(h=>h.textContent.trim()), "
    + "pie: (function(){var el=document.querySelectorAll('.chart')[2]; "
    + "var c=echarts.getInstanceByDom(el); "
    + "return c ? c.getOption().series[0].data : 'NOCHART';})()})",
    lambda v: print("[stats]", v)))
QTimer.singleShot(4000, lambda: (app.quit(), print("DONE"))[0])
sys.exit(app.exec())