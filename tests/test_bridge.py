import json
import sys
import zipfile
from pathlib import Path

import pytest
from PySide6.QtCore import QCoreApplication

from app.bridge import BridgeService, _zip_file_tree
from app.config import Config
from app.db import ModDB


@pytest.fixture(scope="session")
def qapp():
    app = QCoreApplication.instance() or QCoreApplication(sys.argv)
    yield app


def _real_jpeg() -> bytes:
    """生成一个可被 QImage 解码的真实 JPEG（缩略图生成需要）。"""
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtGui import QImage
    img = QImage(64, 64, QImage.Format_RGB32)
    img.fill(0x336699)
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "JPG", 85)
    return bytes(buf.data())


_REAL_JPEG = _real_jpeg()


def _mk_var(path: Path, creator="xiaotumo", package="CaoYing", version="2", deps=None):
    meta = {"creatorName": creator, "packageName": package, "version": version,
            "licenseType": "CC BY", "dependencies": deps or {}}
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("meta.json", json.dumps(meta))
        zf.writestr("Saves/scene/preview.jpg", _REAL_JPEG)


@pytest.fixture
def bridge(tmp_path, qapp):
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    db = ModDB(cache_dir / "mods.db")
    cfg = Config(source_dir=str(tmp_path), scan_subdirs=True)
    svc = BridgeService(config=cfg, db=db)
    # 构造两个 mod：CaoYing 依赖 B.Q，B.Q 缺失 → CaoYing 为 missing
    _mk_var(tmp_path / "xiaotumo.CaoYing.2.var",
            deps={"other.BQ.latest": {"licenseType": "CC BY", "dependencies": {}}})
    # Other 依赖 CaoYing → 产生一条 satisfied 边
    _mk_var(tmp_path / "xiaotumo.Other.1.var", package="Other", version="1",
            deps={"xiaotumo.CaoYing.2": {"licenseType": "CC BY", "dependencies": {}}})
    svc.scan_sync()
    yield svc
    db.close()


def test_scan_sync_counts(bridge):
    mods = bridge.get_mods("", "all", "name")
    assert len(mods) == 2


def test_get_mods_search(bridge):
    mods = bridge.get_mods("CaoYing", "all", "name")
    assert len(mods) == 1
    assert mods[0]["package"] == "CaoYing"


def test_get_mods_status_missing(bridge):
    mods = bridge.get_mods("", "missing", "name")
    assert len(mods) == 1
    assert mods[0]["status"] == "missing"


def test_get_mod_detail(bridge):
    mods = bridge.get_mods("", "all", "name")
    detail = bridge.get_mod_detail(mods[0]["file_path"])
    assert detail["file_path"] == mods[0]["file_path"]
    assert len(detail["deps"]) >= 1
    assert detail["file_tree"], "应包含包内文件列表"
    assert detail["has_preview"] is True


def test_get_preview_base64(bridge):
    mods = bridge.get_mods("", "all", "name")
    data = bridge.get_preview(mods[0]["file_path"])
    assert data.startswith("data:image/jpeg;base64,")


def test_get_stats(bridge):
    stats = bridge.get_stats()
    assert stats["total"] == 2
    assert stats["authors"] == {"xiaotumo": 2}


def test_get_duplicates_empty(bridge):
    assert bridge.get_duplicates() == []


def test_get_source_dir_and_select(bridge, tmp_path):
    assert bridge.get_source_dir() == str(tmp_path)
    other = tmp_path / "other"
    other.mkdir()
    bridge.select_directory(str(other))
    assert bridge.get_source_dir() == str(other)


def test_choose_directory_dialog_slots(bridge):
    # 不实际弹窗；验证 slot 返回类型与 select_directory 联动
    assert hasattr(bridge, "choose_directory_dialog")
    # 空路径不改变配置
    bridge.select_directory("")
    assert bridge.get_source_dir() != ""


def test_zip_file_tree(bridge, tmp_path):
    tree = _zip_file_tree(tmp_path / "xiaotumo.CaoYing.2.var")
    names = {t["name"] for t in tree}
    assert "meta.json" in names
    assert "Saves/scene/preview.jpg" in names


def test_get_preview_thumb_caches_and_formats(bridge, tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    from app.preview import thumbnail_cache_path
    mods = bridge.get_mods("", "all", "name")
    fp = mods[0]["file_path"]
    cache = thumbnail_cache_path(Path(fp))
    assert not cache.exists()
    url = bridge.get_preview_thumb(fp)
    assert url.startswith("data:image/jpeg;base64,")
    assert cache.exists(), "首次调用应生成缓存文件"


def test_cleanup_removes_deleted_mod_and_thumb(bridge, tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    mods = bridge.get_mods("", "all", "name")
    assert len(mods) == 2

    # 给第一个 mod 生成缩略图缓存
    fp = mods[0]["file_path"]
    bridge.get_preview_thumb(fp)
    from app.preview import thumbnail_cache_path
    thumb = thumbnail_cache_path(Path(fp))
    assert thumb.exists()

    # 磁盘上删除该 mod 文件 → 清理应删记录 + 缩略图
    Path(fp).unlink()
    r = bridge.cleanup_cache()
    assert r["removed_records"] == 1
    assert r["removed_thumbs"] == 1
    assert not thumb.exists()
    assert len(bridge.get_mods("", "all", "name")) == 1


def test_cleanup_removes_orphan_thumb(bridge, tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    from app.preview import thumbnail_cache_path
    # 伪造一个不对应任何 DB 记录的孤儿缩略图
    orphan = thumbnail_cache_path(Path(tmp_path) / "ghost.var")
    orphan.parent.mkdir(parents=True, exist_ok=True)
    orphan.write_bytes(b"x")
    r = bridge.cleanup_cache()
    assert r["removed_records"] == 0
    assert r["removed_thumbs"] == 1
    assert not orphan.exists()


def test_cleanup_keeps_existing_mod_and_thumb(bridge, tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    mods = bridge.get_mods("", "all", "name")
    bridge.get_preview_thumb(mods[0]["file_path"])
    r = bridge.cleanup_cache()
    assert r["removed_records"] == 0
    assert r["removed_thumbs"] == 0
    assert len(bridge.get_mods("", "all", "name")) == 2


def test_get_filter_options_authors_and_versions(bridge):
    opts = bridge.get_filter_options()
    # fixture 两个 mod 作者均为 xiaotumo；无 programVersion → vam_versions 为空列表
    assert opts["authors"] == ["xiaotumo"]
    assert opts["vam_versions"] == []
    assert isinstance(opts["vam_versions"], list)


def _mk_var_with_program(path: Path, creator="xiaotumo", package="CaoYing",
                        version="2", program="VaM_1.20.77"):
    meta = {"creatorName": creator, "packageName": package, "version": version,
            "programVersion": program, "licenseType": "CC BY", "dependencies": {}}
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("meta.json", json.dumps(meta))
        zf.writestr("Saves/scene/preview.jpg", _REAL_JPEG)


def test_get_filter_options_unknown_excluded(tmp_path, qapp):
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    from app.bridge import BridgeService
    db = ModDB(cache_dir / "mods.db")
    cfg = Config(source_dir=str(tmp_path))
    svc = BridgeService(config=cfg, db=db)
    _mk_var_with_program(tmp_path / "a.VaM.1.var", program="VaM_1.20.77")
    _mk_var_with_program(tmp_path / "b.NoV.1.var", package="NoProg", program=None)
    svc.scan_sync()
    opts = svc.get_filter_options()
    assert "VaM_1.20.77" in opts["vam_versions"]
    assert not any(v == "" for v in opts["vam_versions"])
    db.close()


def test_get_mods_author_filter(bridge):
    mods = bridge.get_mods("", "all", "name", "xiaotumo", "")
    assert len(mods) == 2
    assert all(m["creator"] == "xiaotumo" for m in mods)


def test_get_mods_author_unknown(tmp_path, qapp):
    # parser 会对缺 creator 的 var 用文件名兜底，故直接插一条空 creator 记录验证过滤逻辑
    from app.bridge import BridgeService, UNKNOWN_FILTER
    from app.models import ModInfo
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    db = ModDB(cache_dir / "mods.db")
    svc = BridgeService(config=Config(source_dir=str(tmp_path)), db=db)
    ghost = tmp_path / "ghost.var"
    ghost.write_bytes(b"not a zip")
    mod = ModInfo(file_path=str(ghost), file_name="ghost.var",
                  size_bytes=9, mtime=1.0, creator="", package="Ghost",
                  vam_version="VaM_1.20.77")
    db.upsert(str(tmp_path), mod)
    mods = svc.get_mods("", "all", "name", UNKNOWN_FILTER, "")
    assert len(mods) == 1
    assert mods[0]["package"] == "Ghost"
    db.close()


def test_get_mods_vam_filter(tmp_path, qapp):
    from app.bridge import BridgeService, UNKNOWN_FILTER
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    db = ModDB(cache_dir / "mods.db")
    cfg = Config(source_dir=str(tmp_path))
    svc = BridgeService(config=cfg, db=db)
    _mk_var_with_program(tmp_path / "a.VaM.1.var", program="VaM_1.20.77")
    _mk_var_with_program(tmp_path / "b.NoV.1.var", package="NoProg", program=None)
    svc.scan_sync()

    mods = svc.get_mods("", "all", "name", "", "VaM_1.20.77")
    assert len(mods) == 1
    assert mods[0]["package"] == "CaoYing"

    mods = svc.get_mods("", "all", "name", "", UNKNOWN_FILTER)
    assert len(mods) == 1
    assert mods[0]["package"] == "NoProg"
    db.close()


def test_get_mods_author_and_vam_combined(tmp_path, qapp):
    from app.bridge import BridgeService
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    db = ModDB(cache_dir / "mods.db")
    cfg = Config(source_dir=str(tmp_path))
    svc = BridgeService(config=cfg, db=db)
    _mk_var_with_program(tmp_path / "a.VaM.1.var", creator="alice", program="VaM_1.20.77")
    _mk_var_with_program(tmp_path / "b.VaM.2.var", creator="bob", program="VaM_1.20.77")
    svc.scan_sync()
    mods = svc.get_mods("", "all", "name", "alice", "VaM_1.20.77")
    assert len(mods) == 1
    assert mods[0]["creator"] == "alice"
    db.close()


def test_filter_options_cache_invalidates_after_scan(bridge, tmp_path):
    # 首次读取缓存选项（不含 New）
    opts0 = bridge.get_filter_options()
    assert "NewAuthor" not in opts0["authors"]
    # 新增带新作者与 programVersion 的 mod 后扫描，缓存应失效并反映新值
    _mk_var_with_program(tmp_path / "NewAuthor.New.1.var", creator="NewAuthor",
                         package="New", program="VaM_9.9.9")
    bridge.scan_sync()
    opts1 = bridge.get_filter_options()
    assert "NewAuthor" in opts1["authors"]
    assert "VaM_9.9.9" in opts1["vam_versions"]


# ---------- 导出（含依赖 → DEP） ----------

def _make_dep_chain(tmp_path):
    """构造依赖链：A → B → C；C 含一个缺失依赖。返回各 var 路径。"""
    base = tmp_path / "chains"
    base.mkdir()
    c = base / "xiaotumo.C.1.var"
    _mk_var(c, package="C", version="1",
            deps={"other.Gone.latest": {"licenseType": "CC BY", "dependencies": {}}})
    b = base / "xiaotumo.B.1.var"
    _mk_var(b, package="B", version="1",
            deps={"xiaotumo.C.1": {"licenseType": "CC BY", "dependencies": {}}})
    a = base / "xiaotumo.A.1.var"
    _mk_var(a, package="A", version="1",
            deps={"xiaotumo.B.1": {"licenseType": "CC BY", "dependencies": {}}})
    return a, b, c


def test_resolve_export_files_recursive_deps(bridge, tmp_path):
    a, b, c = _make_dep_chain(tmp_path)
    bridge.scan_sync()
    mods = bridge._load_mods()
    main_path, dep_paths, missing = bridge._resolve_export_files(mods, str(a))
    assert main_path == str(a)
    assert str(b) in dep_paths
    assert str(c) in dep_paths
    assert missing == ["other.Gone.latest"]
    # 去重：主 MOD 不含在依赖中
    assert str(a) not in dep_paths
    assert len(dep_paths) == len(set(dep_paths))


def test_resolve_export_files_cycle_safe(bridge, tmp_path):
    # A → B → A 环形依赖，不应无限循环
    x = tmp_path / "cyc"
    x.mkdir()
    a = x / "xiaotumo.A.1.var"
    _mk_var(a, package="A", version="1",
            deps={"xiaotumo.B.1": {"licenseType": "CC BY", "dependencies": {}}})
    b = x / "xiaotumo.B.1.var"
    _mk_var(b, package="B", version="1",
            deps={"xiaotumo.A.1": {"licenseType": "CC BY", "dependencies": {}}})
    bridge.scan_sync()
    mods = bridge._load_mods()
    main_path, dep_paths, missing = bridge._resolve_export_files(mods, str(a))
    assert main_path == str(a)
    assert str(b) in dep_paths
    assert not missing


def test_resolve_export_files_highest_version(bridge, tmp_path):
    x = tmp_path / "ver"
    x.mkdir()
    a = x / "xiaotumo.A.1.var"
    _mk_var(a, package="A", version="1",
            deps={"xiaotumo.B.2": {"licenseType": "CC BY", "dependencies": {}}})
    b2 = x / "xiaotumo.B.2.var"
    _mk_var(b2, package="B", version="2")
    b1 = x / "xiaotumo.B.1.var"
    _mk_var(b1, package="B", version="1")
    bridge.scan_sync()
    mods = bridge._load_mods()
    main_path, dep_paths, missing = bridge._resolve_export_files(mods, str(a))
    assert str(b2) in dep_paths
    assert str(b1) not in dep_paths
    assert not missing


def test_export_mod_copies_to_dep_folder(bridge, tmp_path, monkeypatch):
    a, b, c = _make_dep_chain(tmp_path)
    bridge.scan_sync()
    target = tmp_path / "out"
    target.mkdir()
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog.getExistingDirectory",
                        lambda *a, **k: str(target))
    fake_infos = []
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr("PySide6.QtWidgets.QMessageBox.information", lambda *a, **k: fake_infos.append(a))
    ret = bridge.export_mod(str(a))
    assert ret == "ok"
    assert (target / "xiaotumo.A.1.var").exists()
    assert (target / "DEP" / "xiaotumo.B.1.var").exists()
    assert (target / "DEP" / "xiaotumo.C.1.var").exists()
    assert fake_infos, "应弹出汇总框"


def test_export_mod_cancel_no_side_effect(bridge, tmp_path, monkeypatch):
    a, volatile, c = _make_dep_chain(tmp_path)
    bridge.scan_sync()
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog.getExistingDirectory",
                        lambda *a, **k: "")
    ret = bridge.export_mod(str(a))
    assert ret == "cancelled"
    assert not (tmp_path / "out2" / "xiaotumo.A.1.var").exists()


def test_export_mod_not_found(bridge, tmp_path, monkeypatch):
    warns = []
    monkeypatch.setattr("PySide6.QtWidgets.QMessageBox.warning", lambda *a, **k: warns.append(a))
    ret = bridge.export_mod(str(tmp_path / "ghost.var"))
    assert ret == "not_found"
    assert warns


# ---------- 详情依赖子树图 ----------

def test_mod_dependency_graph_recursive(bridge, tmp_path):
    a, b, c = _make_dep_chain(tmp_path)
    bridge.scan_sync()
    g = bridge.get_mod_dependency_graph(str(a))
    names = {n["name"] for n in g["nodes"]}
    assert "xiaotumo.A" in names
    assert "xiaotumo.B" in names
    assert "xiaotumo.C" in names
    # 缺失依赖虚节点
    assert "other.Gone.latest" in names
    miss = [n for n in g["nodes"] if n["is_missing"]]
    assert [m["name"] for m in miss] == ["other.Gone.latest"]
    # 边状态齐全
    st = {e["status"] for e in g["edges"]}
    assert st == {"satisfied", "missing"}
    # 已安装节点带 file_path，虚节点无
    for n in g["nodes"]:
        if n["is_missing"]:
            assert "file_path" not in n
        else:
            assert "file_path" in n


def test_mod_dependency_graph_cycle_safe(bridge, tmp_path):
    x = tmp_path / "cyc"
    x.mkdir()
    a = x / "xiaotumo.A.1.var"
    _mk_var(a, package="A", version="1",
            deps={"xiaotumo.B.1": {"licenseType": "CC BY", "dependencies": {}}})
    b = x / "xiaotumo.B.1.var"
    _mk_var(b, package="B", version="1",
            deps={"xiaotumo.A.1": {"licenseType": "CC BY", "dependencies": {}}})
    bridge.scan_sync()
    g = bridge.get_mod_dependency_graph(str(a))
    names = {n["name"] for n in g["nodes"]}
    assert names == {"xiaotumo.A", "xiaotumo.B"}
    assert len(g["nodes"]) == 2


def test_mod_dependency_graph_highest_version(bridge, tmp_path):
    x = tmp_path / "ver"
    x.mkdir()
    a = x / "xiaotumo.A.1.var"
    _mk_var(a, package="A", version="1",
            deps={"xiaotumo.B.2": {"licenseType": "CC BY", "dependencies": {}}})
    b2 = x / "xiaotumo.B.2.var"
    _mk_var(b2, package="B", version="2")
    b1 = x / "xiaotumo.B.1.var"
    _mk_var(b1, package="B", version="1")
    bridge.scan_sync()
    g = bridge.get_mod_dependency_graph(str(a))
    b_node = next(n for n in g["nodes"] if n["name"] == "xiaotumo.B")
    assert b_node["file_path"] == str(b2)


def test_mod_dependency_graph_mismatch_edge(bridge, tmp_path):
    x = tmp_path / "mm"
    x.mkdir()
    a = x / "xiaotumo.A.1.var"
    _mk_var(a, package="A", version="1",
            deps={"xiaotumo.B.1": {"licenseType": "CC BY", "dependencies": {}}})
    _mk_var(x / "xiaotumo.B.2.var", package="B", version="2")
    bridge.scan_sync()
    g = bridge.get_mod_dependency_graph(str(a))
    assert any(e["status"] == "mismatch" for e in g["edges"])


def test_mod_dependency_graph_not_found(bridge, tmp_path):
    g = bridge.get_mod_dependency_graph(str(tmp_path / "ghost.var"))
    assert g == {"nodes": [], "edges": []}


# ---------- 目录浏览（文件夹支持） ----------

def _mk_tree(tmp_path):
    """构造独立目录树：根/rootmod.var、根/sub/b.var、根/sub/deep/c.var、根/empty/（空目录）。
    返回 (source_dir, svc)。"""
    from app.bridge import BridgeService
    root = tmp_path / "repo"
    root.mkdir()
    _mk_var(root / "rootmod.1.var", package="RootMod", version="1")
    sub = root / "sub"
    sub.mkdir()
    _mk_var(sub / "b.var", package="B", version="1")
    deep = sub / "deep"
    deep.mkdir()
    _mk_var(deep / "c.var", package="C", version="1")
    empty = root / "empty"
    empty.mkdir()
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    db = ModDB(cache_dir / "mods.db")
    svc = BridgeService(config=Config(source_dir=str(root)), db=db)
    svc.scan_sync()
    return root, svc


def test_dir_contents_root(bridge, tmp_path):
    root, svc = _mk_tree(tmp_path)
    r = svc.get_dir_contents("", "", "all", "name")
    assert "error" not in r
    folders = {f["name"]: f for f in r["folders"]}
    assert set(folders) == {"sub", "empty"}  # 空目录也返回
    assert folders["sub"]["rel_path"] == "sub"
    # 根目录直接 mod：rootmod（不含 sub/ 下嵌套 mod）
    pkgs = {m["package"] for m in r["mods"]}
    assert pkgs == {"RootMod"}
    assert r["current"] == ""
    assert r["parent"] is None
    svc._db.close()


def test_dir_contents_subdir(bridge, tmp_path):
    root, svc = _mk_tree(tmp_path)
    r = svc.get_dir_contents("sub", "", "all", "name")
    folders = {f["name"]: f for f in r["folders"]}
    assert folders == {"deep": {"name": "deep", "rel_path": "sub/deep"}}
    assert {m["package"] for m in r["mods"]} == {"B"}
    assert r["current"] == "sub"
    assert r["parent"] == ""
    svc._db.close()


def test_dir_contents_deep_and_parent(bridge, tmp_path):
    root, svc = _mk_tree(tmp_path)
    r = svc.get_dir_contents("sub/deep", "", "all", "name")
    assert {m["package"] for m in r["mods"]} == {"C"}
    assert r["folders"] == []
    assert r["parent"] == "sub"
    # 点面包屑回 sub 层
    r2 = svc.get_dir_contents("sub", "", "all", "name")
    assert r2["parent"] == ""
    svc._db.close()


def test_dir_contents_filter_current_dir_only(bridge, tmp_path):
    root, svc = _mk_tree(tmp_path)
    # 根目录按作者过滤只作用于直接 mod
    r = svc.get_dir_contents("", "", "all", "name", "xiaotumo", "")
    assert {m["package"] for m in r["mods"]} == {"RootMod"}
    # 按 query 过滤
    r2 = svc.get_dir_contents("", "sub", "all", "name")
    assert r2["mods"] == []
    svc._db.close()


def test_dir_contents_oob_error(bridge, tmp_path):
    root, svc = _mk_tree(tmp_path)
    r = svc.get_dir_contents("../../etc", "", "all", "name")
    assert "error" in r
    r2 = svc.get_dir_contents("no_such_dir", "", "all", "name")
    assert "error" in r2
    svc._db.close()