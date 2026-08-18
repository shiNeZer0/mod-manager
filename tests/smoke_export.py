"""导出冒烟：真实 UI 点导出 → mock 选目录 → 验证 DEP 结构。"""
import sys, tempfile
from pathlib import Path
from PySide6.QtCore import QTimer
from PySide6.QtWebEngineCore import QWebEnginePage
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox
from PySide6.QtWebChannel import QWebChannel
import resources_rc
from main import MainWindow
from app.bridge import BridgeService
from app.config import Config

tmp = Path(tempfile.mkdtemp())
from tests.test_bridge import _mk_var
out = tmp / "out"; out.mkdir()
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

QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: str(out))
msgs = []
QMessageBox.information = staticmethod(lambda *a, **k: msgs.append(a[2] if len(a) > 2 else ""))

def js(code, cb): w.web.page().runJavaScript(code, cb)

def verify(tag):
    print(f"[{tag}] msgs={msgs}")
    print(f"  root A:{(out/'xiaotumo.A.1.var').exists()} DEP/B:{(out/'DEP'/'xiaotumo.B.1.var').exists()} DEP/C:{(out/'DEP'/'xiaotumo.C.1.var').exists()}")

QTimer.singleShot(2000, lambda: js("document.querySelector('.card').click()", lambda v: None))
QTimer.singleShot(3000, lambda: js("document.querySelector('.drawer-actions .btn').click()", lambda v: None))
QTimer.singleShot(5000, lambda: (verify("result"), app.quit(), print("DONE"))[0])
sys.exit(app.exec())