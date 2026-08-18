from app.db import ModDB
from app.models import ModInfo, Dependency


def _mk(file_path="C:/x/xiaotumo.CaoYing.2.var", mtime=100.0, size=123):
    return ModInfo(
        file_path=file_path,
        file_name=file_path.rsplit("/", 1)[-1] if "/" in file_path else file_path.rsplit("\\", 1)[-1],
        size_bytes=size, mtime=mtime, creator="xiaotumo", package="CaoYing",
        version="", version_from_name="2",
        deps=[Dependency(key="AshAuryn.Pose_Tools.latest", author="AshAuryn",
                         package="Pose_Tools", version_spec="latest")],
        has_meta=True, parse_ok=True,
    )


def test_upsert_and_iter(tmp_path):
    db = ModDB(tmp_path / "t.db")
    db.upsert("SRC", _mk())
    mods = list(db.iter_mods("SRC"))
    assert len(mods) == 1
    assert mods[0].creator == "xiaotumo"
    assert mods[0].deps[0].package == "Pose_Tools"


def test_fingerprint_and_remove(tmp_path):
    db = ModDB(tmp_path / "t.db")
    db.upsert("SRC", _mk())
    fps = db.get_stale_fingerprints("SRC")
    assert fps == {("SRC", "C:/x/xiaotumo.CaoYing.2.var", 123, 100.0)}

    db.remove_deleted("SRC", set())   # 磁盘上没有 → 全删
    assert list(db.iter_mods("SRC")) == []


def test_partial_remove(tmp_path):
    db = ModDB(tmp_path / "t.db")
    db.upsert("SRC", _mk())
    db.remove_deleted("SRC", {"C:/x/xiaotumo.CaoYing.2.var"})
    assert len(list(db.iter_mods("SRC"))) == 1


def test_touch_scan(tmp_path):
    db = ModDB(tmp_path / "t.db")
    db.touch_scan("SRC", 12345.0)
    assert db.last_scan("SRC") == 12345.0