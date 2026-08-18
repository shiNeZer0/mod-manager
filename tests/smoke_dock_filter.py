"""底部浮动筛选容器冒烟：fixed 全宽贴底 + 单容器展开 + 摘要渲染。"""
import sys
from PySide6.QtCore import QTimer
from PySide6.QtWebEngineCore import QWebEnginePage
from PySide6.QtWidgets import QApplication
import resources_rc
from main import MainWindow
from app.bridge import BridgeService
from app.config import Config

app = QApplication(sys.argv)
cfg = Config(); cfg.source_dir = r"G:\Download\xiaotumo_Collection"
w = MainWindow(BridgeService(config=cfg))
page = QWebEnginePage(w.web)
w.web.setPage(page)
from PySide6.QtWebChannel import QWebChannel
w.channel = QWebChannel(page); w.channel.registerObject("bridge", w.bridge)
page.setWebChannel(w.channel); w._load_page(); w.show()

def js(code, cb): w.web.page().runJavaScript(code, cb)

def probe(tag, code):
    js(code, lambda v: print(f"[{tag}]", v))

probe_dock = "JSON.stringify({dock: !!document.querySelector('.filter-dock'), dockPos: document.querySelector('.filter-dock') ? getComputedStyle(document.querySelector('.filter-dock')).position : '-', fields: !!document.querySelector('.filter-fields'), fab: !!document.querySelector('.filter-fab'), cards: document.querySelectorAll('.card').length})"
probe_fields = "JSON.stringify({nSels: document.querySelectorAll('.filter-fields select').length, aOpts: document.querySelectorAll('.filter-fields select')[2] ? document.querySelectorAll('.filter-fields select')[2].options.length : 0, vOpts: document.querySelectorAll('.filter-fields select')[3] ? document.querySelectorAll('.filter-fields select')[3].options.length : 0, hasReset: !!document.querySelector('.filter-fields .btn')})"
fab_b64 = "(function(){var f=document.querySelector('.filter-fab'); var t=f?f.textContent:'NOFAB'; return btoa(unescape(encodeURIComponent(t)));})()"

QTimer.singleShot(2500, lambda: probe("default", probe_dock))
QTimer.singleShot(3000, lambda: js("document.querySelector('.filter-fab').click()", lambda v: None))
QTimer.singleShot(3800, lambda: probe("open", probe_dock))
QTimer.singleShot(4300, lambda: probe("open-fields", probe_fields))
QTimer.singleShot(5000, lambda: js("(function(){var s=document.querySelectorAll('.filter-fields select')[2]; s.value=s.options[1].value; s.dispatchEvent(new Event('change'));})()", lambda v: None))
QTimer.singleShot(5800, lambda: probe("after-filter", fab_b64))
QTimer.singleShot(6500, lambda: js("document.querySelector('.filter-fields .btn:last-child').click()", lambda v: None))
QTimer.singleShot(7300, lambda: probe("closed", probe_dock))
QTimer.singleShot(8000, lambda: (app.quit(), print("DONE"))[0])
sys.exit(app.exec())