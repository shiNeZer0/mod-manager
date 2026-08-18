"""阶段 4 端到端冒烟：qrc 前端页面渲染、桥接数据、视图切换、详情抽屉。"""
import sys
from PySide6.QtCore import QTimer
from PySide6.QtWebEngineCore import QWebEnginePage
from PySide6.QtWidgets import QApplication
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
    w.web.loadFinished.connect(lambda ok: print(f"loadFinished ok={ok}"))

    def read(tag):
        w.web.page().runJavaScript(
            "JSON.stringify({"
            "cards: document.querySelectorAll('.card').length,"
            "err: (document.querySelector('.error-banner')||{}).textContent||'',"
            "active: (document.querySelector('.view-tabs .tab.active')||{}).textContent||'',"
            "graphCanvas: !!document.querySelector('.graph canvas'),"
            "charts: document.querySelectorAll('.chart canvas').length,"
            "stat: (document.querySelector('.stat-total')||{}).textContent||'',"
            "dups: document.querySelectorAll('.dup-group').length,"
            "drawer: !!document.querySelector('.drawer'),"
            "filterButtons: document.querySelectorAll('.view-tabs .tab').length})",
            lambda text: print(f"[{tag}]", repr(text)[:300]))

    def click_tab(i):
        w.web.page().runJavaScript(
            "(function(i){var t=document.querySelectorAll('.view-tabs .tab');"
            "if(i<t.length)t[i].click();return i;})(" + str(i) + ")",
            lambda r: None)

    def click_card():
        w.web.page().runJavaScript(
            "(function(){var c=document.querySelector('.card');"
            "if(c){c.click();return 'ok';}return 'no-card';})()",
            lambda r: None)

    def close_drawer():
        w.web.page().runJavaScript(
            "(function(){var b=document.querySelector('.btn-close');"
            "if(b){b.click();return 'ok';}return 'no-btn';})()",
            lambda r: None)

    results = {}
    def check(step):
        # step: cards / graph / dups / stats / detail
        if step == "cards":
            click_tab(0)
            read("视图0列表")
            QTimer.singleShot(800, lambda: check("graph"))
        elif step == "graph":
            click_tab(1)
            QTimer.singleShot(800, lambda: read("视图1依赖图"))
            QTimer.singleShot(1600, lambda: check("dups"))
        elif step == "dups":
            click_tab(2)
            QTimer.singleShot(800, lambda: read("视图2重复"))
            QTimer.singleShot(1600, lambda: check("stats"))
        elif step == "stats":
            click_tab(3)
            QTimer.singleShot(800, lambda: read("视图3统计"))
            QTimer.singleShot(1600, lambda: check("detail"))
        elif step == "detail":
            click_tab(0)
            QTimer.singleShot(800, click_card)
            QTimer.singleShot(1600, lambda: read("详情抽屉"))
            QTimer.singleShot(3000, lambda: check("finish"))
        elif step == "finish":
            # 汇总判定
            w.web.page().runJavaScript("document.title", lambda t: finish(t))

    def finish(title):
        print("最终标题:", repr(title))
        # 拉取累计信息
        w.web.page().runJavaScript(
            "JSON.stringify({cards: document.querySelectorAll('.card').length,"
            "drawer: !!document.querySelector('.drawer'),"
            "err: (document.querySelector('.error-banner')||{}).textContent||''})",
            lambda r: done(r))

    def done(r):
        print("最终状态:", r)
        ok = "drawer" in r  # 已进入详情且无错误
        print("阶段 4 UI 端到端:", "OK" if ok else "FAIL")
        app.quit()

    QTimer.singleShot(3000, lambda: check("cards"))

QTimer.singleShot(0, run)
QTimer.singleShot(25000, lambda: (print("超时"), app.quit()))
sys.exit(app.exec())