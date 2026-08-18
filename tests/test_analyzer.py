from app.analyzer import analyze_mods, find_duplicates
from app.models import ModInfo, Dependency


def _mod(path, creator, package, version="", version_from_name="", deps=None, parse_ok=True, hash_md5=""):
    return ModInfo(
        file_path=path, file_name=path.rsplit("/", 1)[-1],
        size_bytes=1, mtime=1.0, creator=creator, package=package,
        version=version, version_from_name=version_from_name, deps=deps or [],
        parse_ok=parse_ok, hash_md5=hash_md5,
    )


def test_missing_dependency():
    mods = [_mod("A.1.var", "A", "P1", version_from_name="1",
                 deps=[Dependency("B.Q.latest", "B", "Q", "latest")])]
    result = analyze_mods(mods)
    a = result.by_mod["A.P1"]
    assert a.missing_count == 1
    assert a.deps[0].status == "missing"
    assert result.missing_total == 1


def test_latest_satisfied():
    mods = [
        _mod("A.P1.1.var", "A", "P1", version_from_name="1",
             deps=[Dependency("B.Q.latest", "B", "Q", "latest")]),
        _mod("B.Q.3.var", "B", "Q", version_from_name="3"),
    ]
    result = analyze_mods(mods)
    assert result.by_mod["A.P1"].deps[0].status == "satisfied"


def test_version_mismatch():
    mods = [
        _mod("A.P1.1.var", "A", "P1", version_from_name="1",
             deps=[Dependency("B.Q.5", "B", "Q", "5")]),
        _mod("B.Q.3.var", "B", "Q", version_from_name="3"),
    ]
    result = analyze_mods(mods)
    check = result.by_mod["A.P1"].deps[0]
    assert check.status == "version_mismatch"
    assert check.found_versions == ["3"]


def test_backrefs():
    mods = [
        _mod("A.P1.1.var", "A", "P1", version_from_name="1",
             deps=[Dependency("B.Q.latest", "B", "Q", "latest")]),
        _mod("C.R.1.var", "C", "R", version_from_name="1",
             deps=[Dependency("B.Q.latest", "B", "Q", "latest")]),
        _mod("B.Q.3.var", "B", "Q", version_from_name="3"),
    ]
    result = analyze_mods(mods)
    assert sorted(result.by_mod["B.Q"].backrefs) == ["A.P1", "C.R"]


def test_cycle_detection():
    mods = [
        _mod("A.P1.1.var", "A", "P1", version_from_name="1",
             deps=[Dependency("B.Q.latest", "B", "Q", "latest")]),
        _mod("B.Q.1.var", "B", "Q", version_from_name="1",
             deps=[Dependency("A.P1.latest", "A", "P1", "latest")]),
    ]
    result = analyze_mods(mods)
    assert result.cycles, "应检测到 A→B→A 环"
    assert result.cycles[0] in (["A.P1", "B.Q", "A.P1"], ["B.Q", "A.P1", "B.Q"])


def test_per_author():
    mods = [
        _mod("A.P1.1.var", "xiaotumo", "P1", version_from_name="1"),
        _mod("A.P2.1.var", "xiaotumo", "P2", version_from_name="1"),
        _mod("B.Q.1.var", "other", "Q", version_from_name="1"),
    ]
    result = analyze_mods(mods)
    assert result.per_author == {"xiaotumo": 2, "other": 1}


def test_duplicates_version_group():
    mods = [
        _mod("A.P1.1.var", "A", "P1", version_from_name="1"),
        _mod("A.P1.2.var", "A", "P1", version_from_name="2"),
    ]
    groups = find_duplicates(mods)
    assert len(groups) == 1
    assert groups[0].key == "A.P1"
    assert groups[0].version_list == ["1", "2"]
    assert not groups[0].is_strong


def test_duplicates_strong_md5():
    mods = [
        _mod("A.P1.1.var", "A", "P1", version_from_name="1", hash_md5="abc"),
        _mod("A.P1.2.var", "A", "P1", version_from_name="2", hash_md5="abc"),
    ]
    groups = find_duplicates(mods)
    assert groups[0].is_strong
    assert len(groups[0].strong_duplicates) == 1


def test_no_duplicates():
    mods = [_mod("A.P1.1.var", "A", "P1", version_from_name="1")]
    assert find_duplicates(mods) == []