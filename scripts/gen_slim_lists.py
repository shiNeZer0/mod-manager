"""生成 PyInstaller slim spec 的 binaries/datas 清单（含正确 dest 路径）。
以模块依赖闭包 + QtWebEngine 部署必需资源为准，排除 devtools/debug/qml/metatypes/多余 locale。
"""
import os
from PyInstaller.depend import bindepend
from PyInstaller.utils.hooks.qt import QtLibraryInfo

PS = os.path.normpath(r"D:\Environment\Scoop\apps\miniconda3\current\Lib\site-packages\PySide6")
info = QtLibraryInfo("PySide6")
REL = "PySide6"  # qt_rel_dir

def mb(n): return round(n / 1048576, 1)

# ---------- 1. 依赖闭包 DLL（以 QtWebEngineWidgets.pyd 递归） ----------
def impdll(full):
    out = set()
    for name, path in bindepend.get_imports(full):
        if path and "PySide6" in path and path != full:
            out.add(os.path.normpath(path))
    return out

entry = os.path.join(PS, "QtWebEngineWidgets.pyd")
seen = set(); queue = [entry]
while queue:
    f = queue.pop()
    if f in seen: continue
    seen.add(f)
    for d in impdll(f): queue.append(d)

dll_whitelist = [f for f in seen if f.endswith(".dll")]
opengl_dll = os.path.join(PS, "Qt6OpenGL.dll")
if opengl_dll not in dll_whitelist and os.path.exists(opengl_dll):
    dll_whitelist.append(opengl_dll)

binaries = [(f, REL) for f in dll_whitelist]                      # Qt6*.dll / MSVC 运行时 -> PySide6\
opengl32sw = os.path.join(PS, "opengl32sw.dll")
if os.path.exists(opengl32sw):
    binaries.append((opengl32sw, REL))
helper = os.path.join(info.location["LibraryExecutablesPath"], "QtWebEngineProcess.exe")
if os.path.exists(helper):
    binaries.append((helper, REL))                                # 辅助进程与 Qt6WebEngineCore.dll 同目录

# ---------- 2. datas：webengine 资源（去 devtools / debug） ----------
datas = []
res = os.path.join(PS, "resources")
if os.path.isdir(res):
    for f in os.listdir(res):
        p = os.path.join(res, f)
        if not os.path.isfile(p): continue
        base = f.lower()
        if "devtools" in base or ".debug." in base:   # devtools(PW) 与 debug 用不到
            continue
        datas.append((p, os.path.join(REL, "resources")))   # icudtl/v8/*.pak

# locales 只留 en-US + zh-CN
loc_dir = os.path.join(PS, "translations", "qtwebengine_locales")
for f in os.listdir(loc_dir):
    if f.lower() in ("en-us.pak", "zh-cn.pak"):
        datas.append((os.path.join(loc_dir, f), os.path.join(REL, "translations", "qtwebengine_locales")))

# Qt 内置翻译：QFileDialog 按钮中文（qtbase + qt）
for f in ("qtbase_zh_CN.qm", "qt_zh_CN.qm"):
    p = os.path.join(PS, "translations", f)
    if os.path.isfile(p):
        datas.append((p, os.path.join(REL, "translations")))

# ---------- 3. plugins：platforms / imageformats / tls / networkinformation ----------
plug_root = os.path.join(PS, "plugins")
for sub in ("platforms", "imageformats", "tls", "networkinformation"):
    d = os.path.join(plug_root, sub)
    if not os.path.isdir(d): continue
    for f in os.listdir(d):
        p = os.path.join(d, f)
        if os.path.isfile(p):
            datas.append((p, os.path.join(REL, "plugins", sub)))

# ---------- 汇总 ----------
total_bin = mb(sum(os.path.getsize(s) for s, _ in binaries))
total_dat = mb(sum(os.path.getsize(s) for s, _ in datas))
print(f"binaries: {len(binaries)} 个  {total_bin}MB   datas: {len(datas)} 个  {total_dat}MB")
print(f"合计收集: {round(total_bin + total_dat, 1)}MB")
print("\nbinaries:")
for s, d in sorted(binaries, key=lambda x: -os.path.getsize(x[0])):
    print(f"  {os.path.basename(s):38s} {mb(os.path.getsize(s)):6.1f} MB  -> {d}")
print("\ndatas:")
for s, d in datas:
    print(f"  {os.path.relpath(s, PS):52s} -> {d}")

out = os.path.join(r"E:\AI-Coding\mod-manager\build", "slim_lists.py")
os.makedirs(os.path.dirname(out), exist_ok=True)
with open(out, "w", encoding="utf-8") as fp:
    fp.write("# 自动生成：PyInstaller slim binaries/datas 清单\n")
    fp.write("SLIM_BINARIES = %r\n" % binaries)
    fp.write("SLIM_DATAS = %r\n" % datas)
print(f"\n已写入 {out}")