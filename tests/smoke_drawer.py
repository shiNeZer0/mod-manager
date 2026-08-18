"""抽屉动画冒烟：确认打开态 opacity=1 + drawer translateX(0)，关闭后消失。"""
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

    PROBE = """
    (function(){
      var ov = document.querySelector('.drawer-overlay');
      if (!ov) return 'closed';
      var os = getComputedStyle(ov), ds = getComputedStyle(document.querySelector('.drawer'));
      return JSON.stringify({op: os.opacity, disp: os.display, drawer: ds.transform,
                             ovTrans: os.transitionProperty, drTrans: ds.transitionProperty});
    })()
    """
    def probe(tag):
        w.web.page().runJavaScript(PROBE, lambda v: print(f"[{tag}]", repr(v)[:200]))

    # t=1400ms 打开抽屉（data 就绪后）
    QTimer.singleShot(1400, lambda: w.web.page().runJavaScript(
        "(function(){var c=document.querySelector('.card');if(c){c.click();return 'ok';}return 'no';})()",
        lambda r: print("[click]", r)))
    # t=1700ms 打开过渡进行中（应可见 transition 属性）
    QTimer.singleShot(1700, lambda: probe("entering"))
    # t=2100ms 打开完成（opacity 应=1 且 drawer 平移到 0）
    QTimer.singleShot(2100, lambda: probe("open-done"))
    # t=3200ms 点关闭
    QTimer.singleShot(3200, lambda: w.web.page().runJavaScript(
        "(function(){var b=document.querySelector('.btn-close');if(b){b.click();return 'ok';}return 'no';})()",
        lambda r: print("[close]", r)))
    # t=3800ms 关闭过渡中
    QTimer.singleShot(3800, lambda: probe("leaving"))
    # t=4400ms 关闭完成（应 closed）
    QTimer.singleShot(4400, lambda: probe("closed-done"))
    QTimer.singleShot(5000, lambda: (app.quit(), print("DONE"))[0])

run()
sys.exit(app.exec())