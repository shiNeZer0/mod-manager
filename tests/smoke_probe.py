"""阶段 3 桥接诊断：检查 qwebchannel.js 与 channel 状态。"""
import sys
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from main import MainWindow
from app.bridge import BridgeService

app = QApplication(sys.argv)
w = MainWindow(BridgeService())
w.show()

def probe():
    js = """(function(){
      var lines = [];
      lines.push('typeof qt=' + (typeof qt));
      lines.push('typeof QWebChannel=' + (typeof QWebChannel));
      lines.push('transport=' + (typeof qt !== 'undefined' && qt.webChannelTransport !== undefined));
      return lines.join(' | ');
    })()"""
    def cb(text):
        print("PROBE:", text)
        app.quit()
    w.web.page().runJavaScript(js, cb)

QTimer.singleShot(3000, probe)
QTimer.singleShot(15000, lambda: (print("超时"), app.quit()))
sys.exit(app.exec())
