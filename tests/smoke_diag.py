"""诊断 D5：真实 qrc 页面，view.show + 多时间点探测。"""
import sys
from PySide6.QtCore import QTimer, QUrl
from PySide6.QtWebEngineCore import QWebEnginePage
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication
import resources_rc
from main import MainWindow
from app.bridge import BridgeService
from app.config import Config

app = QApplication(sys.argv)

class DiagPage(QWebEnginePage):
    def javaScriptConsoleMessage(self, level, msg, line, source):
        print(f"[JS-{level}] {msg}")

def run():
    cfg = Config(); cfg.source_dir = r"G:\Download\xiaotumo_Collection"
    bridge = BridgeService(config=cfg)
    w = MainWindow(bridge)
    w.web.setPage(DiagPage(w.web))
    from PySide6.QtWebChannel import QWebChannel
    w.channel = QWebChannel(w.web.page())
    w.channel.registerObject("bridge", bridge)
    w.web.page().setWebChannel(w.channel)
    w._load_page()
    w.show()
    w.web.loadFinished.connect(lambda ok: print(f"loadFinished ok={ok}"))

    def probe(n):
        def cb(v):
            print(f"probe{n}:", repr(v)[:400])
        w.web.page().runJavaScript(
            "JSON.stringify({ready: document.readyState, title: document.title, "
            "err: document.querySelector('.error-banner') ? "
            "document.querySelector('.error-banner').textContent : '', "
            "cards: document.querySelectorAll('.card').length, "
            "hasApp: !!document.querySelector('#app'), "
            "hasVue: typeof Vue !== 'undefined', hasEcharts: typeof echarts !== 'undefined', "
            "stat: document.querySelector('.stat-total') ? "
            "document.querySelector('.stat-total').textContent : ''})", cb)
        if n < 12:
            QTimer.singleShot(400, lambda: probe(n + 1))
        else:
            app.quit()
    QTimer.singleShot(300, lambda: probe(1))

QTimer.singleShot(0, run)
QTimer.singleShot(30000, lambda: (print("超时"), app.quit()))
sys.exit(app.exec())