"""诊断 V16：隔离测试 get_mods 显式参数 + scan 信号，不经过 MainWindow placeholder。"""
import sys
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineWidgets import QWebEngineView
from app.bridge import BridgeService
from app.config import Config

app = QApplication(sys.argv)
cfg = Config(); cfg.source_dir = r"G:\Download\xiaotumo_Collection"
bridge = BridgeService(config=cfg)
view = QWebEngineView()
ch = QWebChannel(view.page())
ch.registerObject("bridge", bridge)
view.page().setWebChannel(ch)

orig = bridge._on_scan_done
def patched(result):
    # 双层 singleShot：跨两个事件循环刻度，规避同一帧内 emit 导致订阅丢失
    QTimer.singleShot(0, lambda: QTimer.singleShot(0, bridge.scanFinished.emit))
bridge._on_scan_done = patched

html = """<!DOCTYPE html><html><head><meta charset=utf-8>
<script src=qrc:///qtwebchannel/qwebchannel.js></script>
<script>window.__d={};
new QWebChannel(qt.webChannelTransport,function(c){var b=c.objects.bridge;
b.get_mods('','all','name',function(m){window.__d.mods=m.length;});
b.scanFinished.connect(function(){window.__d.finish=true;b.get_stats(function(s){window.__d.total=s.total;});});
b.scan();
});</script></head><body></body></html>"""
view.setHtml(html)
view.show()

def rd():
    def cb(t):
        print("DIAG:", t)
        app.quit()
    view.page().runJavaScript("JSON.stringify(window.__d)", cb)

QTimer.singleShot(7000, rd)
QTimer.singleShot(20000, lambda: (print("超时"), app.quit()))
sys.exit(app.exec())