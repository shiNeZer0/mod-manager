import zipfile
from pathlib import Path

from app.parser import build_modinfo, extract_meta_from_zip, parse_meta_json

FIX = Path(__file__).parent / "fixtures"


def test_parse_meta_json_valid():
    raw = (FIX / "meta_sample.json").read_text(encoding="utf-8")
    data = parse_meta_json(raw)
    assert data["creatorName"] == "xiaotumo"
    assert data["packageName"] == "CaoYing"


def test_parse_meta_json_invalid():
    assert parse_meta_json("{not json") == {}


def test_build_modinfo_deps():
    raw = (FIX / "meta_sample.json").read_text(encoding="utf-8")
    meta = parse_meta_json(raw)
    mod = build_modinfo(Path("C:/x/xiaotumo.CaoYing.2.var"), meta, mtime=1, size=2)
    assert mod.creator == "xiaotumo"
    assert mod.package == "CaoYing"
    assert mod.version_from_name == "2"
    assert len(mod.deps) == 2
    assert mod.deps[0].version_spec == "latest"
    assert mod.deps[1].version_spec == "3"


def test_build_modinfo_fallback():
    meta = {}
    mod = build_modinfo(Path("C:/x/xiaotumo.CaoYing.2.var"), meta, mtime=1, size=2)
    assert mod.creator == "xiaotumo"
    assert mod.package == "CaoYing"


def test_extract_meta_empty_zip(tmp_path):
    p = tmp_path / "bad.var"
    zipfile.ZipFile(p, "w").close()  # 空 zip，无 meta.json
    raw, err = extract_meta_from_zip(p)
    assert raw is None and err == "缺少 meta.json"