import json
import zipfile
from pathlib import Path

from app.config import Config
from app.db import ModDB
from app.scanner import Scanner, find_var_files


def _mk_var(path: Path, creator="xiaotumo", package="CaoYing", version="2"):
    meta = {"creatorName": creator, "packageName": package, "version": version,
            "licenseType": "CC BY", "dependencies": {}}
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("meta.json", json.dumps(meta))


def test_find_var_files(tmp_path):
    (tmp_path / "a.var").write_bytes(b"x")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "b.var").write_bytes(b"y")
    assert len(find_var_files(tmp_path, True)) == 2
    assert len(find_var_files(tmp_path, False)) == 1


def test_scan_incremental(tmp_path):
    db = ModDB(tmp_path / "t.db")
    cfg = Config(source_dir=str(tmp_path))
    _mk_var(tmp_path / "xiaotumo.CaoYing.2.var")

    scanner = Scanner(cfg, db)
    r1 = scanner.scan()
    assert r1.total == 1 and r1.added == 1

    r2 = scanner.scan()   # 未变化 → 复用
    assert r2.reused == 1

    mods = list(db.iter_mods(str(tmp_path)))
    assert len(mods) == 1
    assert mods[0].creator == "xiaotumo"
    assert mods[0].package == "CaoYing"
    assert mods[0].version == "2"


def test_scan_remove_deleted(tmp_path):
    db = ModDB(tmp_path / "t.db")
    cfg = Config(source_dir=str(tmp_path))
    vf = tmp_path / "xiaotumo.A.1.var"
    _mk_var(vf, package="A", version="1")
    Scanner(cfg, db).scan()
    vf.unlink()
    Scanner(cfg, db).scan()
    assert list(db.iter_mods(str(tmp_path))) == []