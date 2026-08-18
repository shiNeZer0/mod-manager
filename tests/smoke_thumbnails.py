"""列表缩略图懒加载 + 清理功能冒烟。"""
import sys
from PySide6.QtCore import QTimer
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
        if "error" in str(level).lower():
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

    def js(code, cb): w.web.page().runJavaScript(code, cb)

    def probe(tag):
        js("""(function(){return JSON.stringify({
          cards: document.querySelectorAll('.card').length,
          imgs: document.querySelectorAll('.card-thumb img').length,
          placeholders: document.querySelectorAll('.thumb-placeholder').length,
          cleanupBtn: !!document.querySelector('.toolbar-actions .btn:nth-of-type(2)'),
          cleanText: (document.querySelector('.toolbar-actions')||{}).textContent||''
        });})()""", lambda v: print(f"[{tag}]", v))

    def scroll_bottom():
        js("window.scrollTo(0, document.body.scrollHeight)", lambda v: None)

    def cleanup_click():
        js("""(function(){var btns=Array.from(document.querySelectorAll('.toolbar-actions .btn'));
              var b=btns.find(x=>x.textContent.includes('清理缓存'));
              if(!b)return 'no-btn'; b.click(); return 'clicked';})()""",
           lambda v: print("[cleanup]", v))

    # t=2.5s 首屏（应只有视口内卡片有图）
    QTimer.singleShot(2500, lambda: probe("first-screen"))
    # t=4s 滚动到底部
    QTimer.singleShot(4000, lambda: (scroll_bottom(), print("[scroll] to bottom"))[1])
    # t=6s 滚动后（视口底部附近应有更多图）
    QTimer.singleShot(6000, lambda: probe("after-scroll"))
    QTimer.singleShot(7500, lambda: (app.quit(), print("DONE"))[0])

run()
sys.exit(app.exec())