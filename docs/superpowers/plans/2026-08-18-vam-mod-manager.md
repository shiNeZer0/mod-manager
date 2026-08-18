# VAM Mod 管理器 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 构建一个本地 VAM mod 管理器桌面应用（PySide6 壳 + 内嵌 Web UI），扫描收藏目录中的 `.var` 包并提供浏览、依赖分析、重复检测、预览图关联等功能。

**Architecture:** 方案 A — PySide6 桌面壳 + QWebEngineView 内嵌 Vue3 前端，QWebChannel 桥接后端 Python 服务；SQLite 增量缓存元数据；PyInstaller 单文件分发。

**Tech Stack:** Python 3.11+, PySide6, QWebEngineView, QWebChannel, Vue3, ECharts, SQLite, pytest, PyInstaller, pyrcc

## Global Constraints

- 代码注释与文档使用中文
- 只管理收藏目录，不涉及 VAM 安装目录（AddonPackages）
- 收藏目录可手动指定，持久化到 `%LOCALAPPDATA%\ModManager\config.json`
- 用户数据（配置、SQLite 缓存、previews 图片）一律放 `%LOCALAPPDATA%\ModManager\`，不放程序目录
- 扫描大 var 包只读 ZIP 中央目录 + meta.json，不解压整包
- 损坏/无 meta.json 的 var 包不中断扫描，标记 parse_ok=False
- pytest 测试框架

---

# 阶段 1：项目骨架 + 扫描引擎 + SQLite 缓存

### Task 1.1: 项目骨架与配置管理

**Files:**
- Create: `pyproject.toml`
- Create: `requirements.txt`
- Create: `.gitignore`
- Create: `app/__init__.py`
- Create: `app/config.py`
- Test: `tests/test_config.py`

**Interfaces:**
- Produces:
  - `app/config.py`:
    - `MOD_MANAGER config` 存储目录 = `%LOCALAPPDATA%\ModManager\`
    - `def get_config_path() -> Path`
    - `def get_cache_dir() -> Path`
    - `def get_preview_cache_dir() -> Path`
    - `class Config`：
      - `source_dir: str`（收藏目录）
      - `load() / save()`（JSON 持久化）
      - `default_source_dir` 首次默认 = `G:\Download\xiaotumo_Collection`

- [ ] **Step 1: 创建项目基础文件**

```toml
# pyproject.toml
[build-system]
requires = ["setuptools"]
build-backend = "setuptools.build_meta"

[project]
name = "vam-mod-manager"
version = "0.1.0"
description = "VAM mod 管理器"
requires-python = ">=3.11"
dependencies = ["PySide6>=6.6"]

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["."]
```

```text
# requirements.txt
PySide6>=6.6
pytest>=8
```

```text
# .gitignore
__pycache__/
*.pyc
.pytest_cache/
build/
dist/
*.spec
.venv/
```

```python
# app/__init__.py
"""VAM Mod 管理器后端包。"""
```

- [ ] **Step 2: 实现 config.py**

```python
# app/config.py
"""配置管理：目录可手动指定，持久化到 %LOCALAPPDATA%\\ModManager\\config.json"""

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

_APP_NAME = "ModManager"
def _home() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))

def get_config_path() -> Path:
    return _home() / _APP_NAME / "config.json"

def get_cache_dir() -> Path:
    d = _home() / _APP_NAME / "cache"
    d.mkdir(parents=True, exist_ok=True)
    return d

def get_preview_cache_dir() -> Path:
    d = _home() / _APP_NAME / "cache" / "previews"
    d.mkdir(parents=True, exist_ok=True)
    return d

DEFAULT_SOURCE_DIR = r"G:\Download\xiaotumo_Collection"

@dataclass
class Config:
    source_dir: str = DEFAULT_SOURCE_DIR
    scan_subdirs: bool = True

    def load(self) -> "Config":
        p = get_config_path()
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                self.source_dir = data.get("source_dir", DEFAULT_SOURCE_DIR)
                self.scan_subdirs = data.get("scan_subdirs", True)
            except (json.JSONDecodeError, OSError):
                pass
        return self

    def save(self) -> None:
        p = get_config_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")
```

- [ ] **Step 3: 写测试并运行**

```python
# tests/test_config.py
from app import config

def test_config_load_save(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    cfg = config.Config().load()
    assert cfg.source_dir == config.DEFAULT_SOURCE_DIR

    cfg.source_dir = r"D:\some\dir"
    cfg.save()
    cfg2 = config.Config().load()
    assert cfg2.source_dir == r"D:\some\dir"

def test_dirs_getters(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert config.get_cache_dir().exists()
    assert config.get_preview_cache_dir().exists()
```

Run: `python -m pytest tests/test_config.py -v`
Expected: 2 PASS

- [ ] **Step 4: 安装依赖并冒烟**

Run: `pip install -r requirements.txt` (若未安装)
Run: `python -m pytest tests/test_config.py -v`
Expected: PASS

- [ ] **Step 5: 提交 (阶段 1.1 结束点，若为 git 仓库)**

```bash
git add -A && git commit -m "feat: 项目骨架与配置管理"
```

---

### Task 1.2: 数据模型 models.py

**Files:**
- Create: `app/models.py`
- Test: `tests/test_models.py`

**Interfaces:**
- Consumes: 无
- Produces:
  - `class Dependency`（key, author, package, version_spec, license, nested: list)
  - `def parse_dependency_key(key: str) -> tuple[author, package, version_spec]`
  - `class ModInfo`（字段见设计文档）
  - `def parse_version_from_name(file_stem: str) -> str`（取最后一段作版本）

- [ ] **Step 1: 实现 models.py**

```python
# app/models.py
"""数据模型定义"""

from dataclasses import dataclass, field


def parse_dependency_key(key: str):
    """解析依赖键 'author.package.version' → (author, package, version_spec)。容忍包名含点。"""
    k = key.strip()
    if not k:
        return "", "", ""
    # 版本号是最后一段（latest 或数字），作者 + 包名是前面部分
    parts = k.rsplit(".", 1)
    if len(parts) == 2:
        head, version_spec = parts
    else:
        head, version_spec = k, "latest"
    # head 里第一个点是作者分隔，其余是包名
    if "." in head:
        author, package = head.split(".", 1)
    else:
        author, package = "", head
    return author, package, version_spec


def parse_version_from_name(file_stem: str) -> str:
    """文件 'creator.package.version' → 版本段（末段）。"""
    parts = file_stem.split(".")
    return parts[-1] if len(parts) > 1 else ""


def parse_creator_package_from_name(file_stem: str) -> tuple[str, str]:
    parts = file_stem.split(".")
    if len(parts) < 2:
        return "", file_stem
    return parts[0], ".".join(parts[1:-1])


@dataclass
class Dependency:
    key: str
    author: str
    package: str
    version_spec: str
    license: str | None = None
    nested: list["Dependency"] = field(default_factory=list)


@dataclass
class ModInfo:
    file_path: str
    file_name: str
    size_bytes: int
    mtime: float
    creator: str = ""
    package: str = ""
    version: str | None = None
    version_from_name: str = ""
    license_type: str | None = None
    description: str | None = None
    deps: list[Dependency] = field(default_factory=list)
    content_list: list[str] = field(default_factory=list)
    vam_version: str | None = None
    has_meta: bool = False
    parse_ok: bool = True
    error: str | None = None
    internal_preview: str | None = None
    external_preview: str | None = None
    hash_md5: str = ""

    @property
    def display_name(self) -> str:
        return f"{self.creator}.{self.package}" if self.creator else self.package or self.file_name
```

- [ ] **Step 2: 写测试并运行**

```python
# tests/test_models.py
from app.models import parse_dependency_key, parse_version_from_name

def test_parse_dependency_key_latest():
    assert parse_dependency_key("AshAuryn.Pose_Tools.latest") == ("AshAuryn", "Pose_Tools", "latest")

def test_parse_dependency_key_versioned():
    assert parse_dependency_key("lv.L-Victoria.3") == ("lv", "L-Victoria", "3")

def test_parse_dependency_key_empty():
    assert parse_dependency_key("") == ("", "", "")

def test_parse_version_from_name():
    assert parse_version_from_name("xiaotumo.CaoYing.2") == "2"
    assert parse_version_from_name("no_version") == ""
```

Run: `python -m pytest tests/test_models.py -v`
Expected: 4 PASS

- [ ] **Step 3: 提交**

```bash
git add -A && git commit -m "feat: 数据模型与依赖键解析"
```

---

### Task 1.3: meta.json 解析器

**Files:**
- Create: `app/parser.py`
- Test: `tests/test_parser.py`（用真实样例 + 构造样例）
- Create: `tests/fixtures/`（样例 meta.json）

**Interfaces:**
- Consumes: `app/models.py`
- Produces:
  - `def parse_meta_json(raw: str) -> dict`（解析 JSON，失败返回 {}）
  - `def build_modinfo(path, meta: dict, *, mtime, size) -> ModInfo`
  - `def extract_meta_from_zip(zip_path: Path) -> tuple[str | None, str | None]` 返回 (meta_json文本, 错误信息)

- [ ] **Step 1: 写 fixture 并实现 parser.py**

```json
// tests/fixtures/meta_sample.json
{
  "licenseType": "CC BY",
  "creatorName": "xiaotumo",
  "packageName": "CaoYing",
  "description": "Boss963",
  "contentList": ["Saves"],
  "programVersion": "1.22.0.3",
  "dependencies": {
    "AshAuryn.Pose_Tools.latest": {"licenseType": "CC BY", "dependencies": {}},
    "lv.L-Victoria.3": {"licenseType": "PC", "dependencies": {}}
  }
}
```

```python
# app/parser.py
"""meta.json 解析与 ModInfo 构建"""

import json
import zipfile
from pathlib import Path

from app.models import Dependency, ModInfo, parse_dependency_key, parse_version_from_name


def parse_meta_json(raw: str) -> dict:
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def _parse_deps(deps_dict: dict) -> list[Dependency]:
    result = []
    for key, info in (deps_dict or {}).items():
        author, package, version_spec = parse_dependency_key(key)
        nested = _parse_deps(info.get("dependencies", {}) if isinstance(info, dict) else {})
        result.append(Dependency(
            key=key, author=author, package=package, version_spec=version_spec,
            license=(info.get("licenseType") if isinstance(info, dict) else None),
            nested=nested,
        ))
    return result


def build_modinfo(
    path: Path,
    meta: dict,
    *,
    mtime: float,
    size: int,
    file_stem: str | None = None,
) -> ModInfo:
    stem = file_stem or path.stem
    mod = ModInfo(
        file_path=str(path),
        file_name=path.name,
        size_bytes=size,
        mtime=mtime,
        creator=str(meta.get("creatorName") or ""),
        package=str(meta.get("packageName") or ""),
        version=meta.get("version"),       # 可能缺失
        version_from_name=parse_version_from_name(stem),
        license_type=meta.get("licenseType"),
        description=meta.get("description"),
        deps=_parse_deps(meta.get("dependencies")),
        content_list=list(meta.get("contentList") or []),
        vam_version=meta.get("programVersion"),
        has_meta=True,
        parse_ok=True,
    )
    if not mod.creator:
        mod.creator, mod.package = (lambda c, p: (c, p))(*_fallback_name(stem, mod.package))
    return mod


def _fallback_name(stem: str, pkg_from_meta: str):
    """meta 缺 creator/package 时从文件名兜底。返回 (creator, package)。"""
    parts = stem.split(".")
    if len(parts) >= 2:
        creator = parts[0]
        package = pkg_from_meta or ".".join(parts[1:-1])
        return creator, package
    return pkg_from_meta or stem, pkg_from_meta or stem


def extract_meta_from_zip(zip_path: Path):
    """打开 var 只读 meta.json。返回 (meta 原文, 错误信息)。"""
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            try:
                raw = zf.read("meta.json").decode("utf-8", errors="replace")
                return raw, None
            except KeyError:
                return None, "缺少 meta.json"
    except (zipfile.BadZipFile, OSError) as e:
        return None, f"ZIP 打开失败: {e}"
```

- [ ] **Step 2: 写测试并运行**

```python
# tests/test_parser.py
import json
from pathlib import Path
from app.models import Dependency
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
    import zipfile
    p = tmp_path / "bad.var"
    zipfile.ZipFile(p, "w").close()  # 空 zip，无 meta.json
    raw, err = extract_meta_from_zip(p)
    assert raw is None and err == "缺少 meta.json"
```

Run: `python -m pytest tests/test_parser.py -v`
Expected: 5 PASS

- [ ] **Step 3: 提交**

```bash
git add -A && git commit -m "feat: meta.json 解析器"
```

---

### Task 1.4: SQLite 缓存层 db.py

**Files:**
- Create: `app/db.py`
- Test: `tests/test_db.py`

**Interfaces:**
- Consumes: `app/config.py` (get_cache_dir), `app/models.py`
- Produces:
  - `class ModDB`:
    - `__init__(db_path: Path | None = None)` 默认用缓存目录 `mods.db`
    - `upsert(source_dir: str, mod: ModInfo) -> None`
    - `get_stale_fingerprints(source_dir: str) -> set[tuple[str, int, float]]`（缓存中已有指纹，返回 file_path+size+mtime）
    - `remove_deleted(source_dir: str, existing: set[str]) -> None`（磁盘已删的缓存行清除）
    - `iter_mods(source_dir: str) -> Iterator[ModInfo]`（从缓存读出全部 ModInfo，含依赖重建）
    - `close()`

- [ ] **Step 1: 实现 db.py**

依赖层级嵌套写入独立表收益不大且加剧复杂度，**YAGNI**：`deps_json` 直接以 JSON 文本存 mods 表，读取时反序列化。

```python
# app/db.py
"""SQLite 元数据缓存层。以 (source_dir, file_path) 为唯一键，增量扫描。

表结构:
- scan_state(source_dir PK, last_scan)
- mods(source_dir, file_path PK, ..., deps_json TEXT)
"""

import json
import sqlite3
from pathlib import Path

from app.config import get_cache_dir
from app.models import Dependency, ModInfo


_SCHEMA = """
CREATE TABLE IF NOT EXISTS scan_state (
    source_dir TEXT PRIMARY KEY,
    last_scan REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS mods (
    source_dir TEXT NOT NULL,
    file_path TEXT NOT NULL,
    file_name TEXT,
    size_bytes INTEGER,
    mtime REAL,
    creator TEXT,
    package TEXT,
    version TEXT,
    version_from_name TEXT,
    license_type TEXT,
    description TEXT,
    content_list TEXT,
    vam_version TEXT,
    has_meta INTEGER,
    parse_ok INTEGER,
    error TEXT,
    internal_preview TEXT,
    external_preview TEXT,
    hash_md5 TEXT,
    deps_json TEXT,
    PRIMARY KEY (source_dir, file_path)
);
"""


def _deps_to_json(deps: list[Dependency]) -> str:
    return json.dumps([{
        "key": d.key, "author": d.author, "package": d.package,
        "version_spec": d.version_spec, "license": d.license,
        "nested": _deps_to_json(d.nested),
    } for d in deps], ensure_ascii=False)


def _di(d: dict) -> Dependency:
    return Dependency(
        key=d.get("key", ""), author=d.get("author", ""), package=d.get("package", ""),
        version_spec=d.get("version_spec", ""), license=d.get("license"),
        nested=[_di(n) for n in d.get("nested", [])],
    )


def _deps_from_json(raw: str | None) -> list[Dependency]:
    if not raw:
        return []
    try:
        return [_di(d) for d in json.loads(raw)]
    except (json.JSONDecodeError, TypeError):
        return []


class ModDB:
    _COLS = "source_dir, file_path, file_name, size_bytes, mtime, creator, package, version, version_from_name, license_type, description, content_list, vam_version, has_meta, parse_ok, error, internal_preview, external_preview, hash_md5, deps_json"

    def __init__(self, db_path: Path | None = None):
        self.db_path = db_path or (get_cache_dir() / "mods.db")
        self._conn = sqlite3.connect(self.db_path)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA)

    def upsert(self, source_dir: str, mod: ModInfo) -> None:
        vals = (source_dir, mod.file_path, mod.file_name, mod.size_bytes, mod.mtime,
                mod.creator, mod.package, mod.version, mod.version_from_name,
                mod.license_type, mod.description, ",".join(mod.content_list),
                mod.vam_version, int(mod.has_meta), int(mod.parse_ok), mod.error,
                mod.internal_preview, mod.external_preview, mod.hash_md5,
                _deps_to_json(mod.deps))
        placeholders = ",".join("?" * len(vals))
        updates = ", ".join(f"{c}=excluded.{c}" for c in self._COLS.split(",")[2:])
        self._conn.execute(
            f"INSERT INTO mods ({self._COLS}) VALUES ({placeholders})"
            f" ON CONFLICT(source_dir, file_path) DO UPDATE SET {updates}",
            vals,
        )
        self._conn.commit()

    def get_stale_fingerprints(self, source_dir: str) -> set:
        rows = self._conn.execute(
            "SELECT source_dir, file_path, size_bytes, mtime FROM mods WHERE source_dir=?",
            (source_dir,),
        ).fetchall()
        return {(r["source_dir"], r["file_path"], r["size_bytes"], r["mtime"]) for r in rows}

    def remove_deleted(self, source_dir: str, existing_paths: set) -> None:
        if existing_paths:
            ph = ",".join("?" * len(existing_paths))
            self._conn.execute(
                f"DELETE FROM mods WHERE source_dir=? AND file_path NOT IN ({ph})",
                (source_dir, *existing_paths),
            )
        else:
            self._conn.execute("DELETE FROM mods WHERE source_dir=?", (source_dir,))
        self._conn.commit()

    def iter_mods(self, source_dir: str):
        rows = self._conn.execute(
            f"SELECT {self._COLS} FROM mods WHERE source_dir=?", (source_dir,)
        ).fetchall()
        for r in rows:
            yield ModInfo(
                file_path=r["file_path"], file_name=r["file_name"],
                size_bytes=r["size_bytes"], mtime=r["mtime"],
                creator=r["creator"] or "", package=r["package"] or "",
                version=r["version"], version_from_name=r["version_from_name"] or "",
                license_type=r["license_type"], description=r["description"],
                deps=_deps_from_json(r["deps_json"]),
                content_list=(r["content_list"].split(",") if r["content_list"] else []),
                vam_version=r["vam_version"], has_meta=bool(r["has_meta"]),
                parse_ok=bool(r["parse_ok"]), error=r["error"],
                internal_preview=r["internal_preview"], external_preview=r["external_preview"],
                hash_md5=r["hash_md5"] or "",
            )

    def touch_scan(self, source_dir: str, ts: float) -> None:
        self._conn.execute(
            "INSERT INTO scan_state (source_dir, last_scan) VALUES (?, ?)"
            " ON CONFLICT(source_dir) DO UPDATE SET last_scan=excluded.last_scan",
            (source_dir, ts),
        )
        self._conn.commit()

    def last_scan(self, source_dir: str) -> float | None:
        row = self._conn.execute(
            "SELECT last_scan FROM scan_state WHERE source_dir=?", (source_dir,)
        ).fetchone()
        return row["last_scan"] if row else None

    def close(self) -> None:
        self._conn.close()

- [ ] **Step 3: 写测试并运行**

```python
# tests/test_db.py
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
```

（`get_stale_fingerprints` 返回集合元素为 tuple：(source_dir, file_path, size_bytes, mtime)，测试按此断言。）

Run: `python -m pytest tests/test_db.py -v`
Expected: 4 PASS

- [ ] **Step 4: 提交**

```bash
git add -A && git commit -m "feat: SQLite 缓存层"
```

---

### Task 1.5: 扫描引擎 scanner.py

**Files:**
- Create: `app/scanner.py`
- Test: `tests/test_scanner.py`（用 tmp 目录构造迷你 var 包）

**Interfaces:**
- Consumes: `app/models.py`, `app/parser.py`, `app/db.py`, `app/config.py`
- Produces:
  - `class ScanProgress`（dataclass: cur, total, msg）
  - `class Scanner`:
    - `__init__(config: Config, db: ModDB)`
    - `set_progress_callback(cb: Callable[[ScanProgress], None])`
    - `scan() -> ScanResult`
  - `class ScanResult`（dataclass: total, added, updated, reused, failed）
  - `def find_var_files(root: Path, recursive: bool) -> list[Path]`

- [ ] **Step 1: 实现 find_var_files 与 Scanner**

```python
# app/scanner.py
"""扫描引擎：枚举 .var，按 (size, mtime) 指纹增量解析 meta.json"""

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from app.config import Config
from app.db import ModDB
from app.models import ModInfo
from app.parser import build_modinfo, extract_meta_from_zip, parse_meta_json


@dataclass
class ScanProgress:
    cur: int = 0
    total: int = 0
    msg: str = ""


@dataclass
class ScanResult:
    total: int = 0
    added: int = 0
    updated: int = 0
    reused: int = 0
    failed: int = 0


def find_var_files(root: Path, recursive: bool = True) -> list[Path]:
    pattern = "**/*.var" if recursive else "*.var"
    return sorted(Path(root).glob(pattern))


class Scanner:
    def __init__(self, config: Config, db: ModDB):
        self.config = config
        self.db = db
        self._cb: Callable[[ScanProgress], None] | None = None

    def set_progress_callback(self, cb):
        self._cb = cb

    def _notify(self, cur: int, total: int, msg: str = "") -> None:
        if self._cb:
            self._cb(ScanProgress(cur, total, msg))

    def scan(self) -> ScanResult:
        src = self.config.source_dir
        root = Path(src)
        result = ScanResult()
        files = find_var_files(root, self.config.scan_subdirs)
        result.total = len(files)
        stale = self.db.get_stale_fingerprints(src)

        for i, path in enumerate(files, start=1):
            self._notify(i, len(files), path.name)
            try:
                stat = path.stat()
            except OSError:
                result.failed += 1
                continue
            fingerprint = (src, str(path), stat.st_size, stat.st_mtime)
            if fingerprint in stale:
                result.reused += 1
                continue

            raw, err = extract_meta_from_zip(path)
            if raw is None:
                mod = ModInfo(
                    file_path=str(path), file_name=path.name,
                    size_bytes=stat.st_size, mtime=stat.st_mtime,
                    has_meta=False, parse_ok=False, error=err,
                )
                result.failed += 1
            else:
                meta = parse_meta_json(raw)
                mod = build_modinfo(path, meta, mtime=stat.st_mtime, size=stat.st_size)
                mod.hash_md5 = _md5(path) if stat.st_size < 16 * 1024 * 1024 else ""
                result.added += 1
            self.db.upsert(src, mod)

        existing_paths = {str(p) for p in files}
        self.db.remove_deleted(src, existing_paths)
        ts = Path(src).stat().st_mtime if Path(src).exists() else 0.0
        self.db.touch_scan(src, ts)
        self._notify(len(files), len(files), "完成")
        return result


def _md5(path: Path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()
```

（注：md5 仅对 <16MB 的小文件计算，避免大包全量读取拖慢扫描；下一阶段重复检测依赖此字段。）

- [ ] **Step 2: 写测试（构造迷你 var 包）并运行**

```python
# tests/test_scanner.py
import json, zipfile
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


def test_scan_incremental(tmp_path, tmp_out):
    db = ModDB(tmp_out / "t.db")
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


def test_scan_remove_deleted(tmp_path, tmp_out):
    db = ModDB(tmp_out / "t.db")
    cfg = Config(source_dir=str(tmp_path))
    vf = tmp_path / "xiaotumo.A.1.var"
    _mk_var(vf, package="A", version="1")
    Scanner(cfg, db).scan()
    vf.unlink()
    Scanner(cfg, db).scan()
    assert list(db.iter_mods(str(tmp_path))) == []
```

Run: `python -m pytest tests/test_scanner.py -v`
Expected: 3 PASS

（`test_scan_incremental`/`test_scan_remove_deleted` 中若可用的 tmp 目录天然可读，直接利用 `tmp_path` 即可，避免额外 fixture。）

- [ ] **Step 3: 真实目录冒烟**

```bash
python -c "
from pathlib import Path
from app.config import Config
from app.db import ModDB
from app.scanner import Scanner
cfg = Config().load()
db = ModDB()
s = Scanner(cfg, db)
s.set_progress_callback(lambda p: print(f'{p.cur}/{p.total} {p.msg}'))
r = s.scan()
print('result:', r)
mods = list(db.iter_mods(cfg.source_dir))
print('count:', len(mods))
for m in mods[:5]:
    print(m.creator, m.package, m.version, 'deps=', len(m.deps))
"
```

Expected: 全量扫描 G:\Download\xiaotumo_Collection 的 16+ 个 var 包全部成功解析，`reused` 第二次为 0（新环境）+ 二次运行出现 reused。

- [ ] **Step 4: 提交**

```bash
git add -A && git commit -m "feat: 扫描引擎与增量缓存"
```

---

# 阶段 2：依赖分析 + 重复检测 + 预览图提取（大纲，实施时细化）

> 阶段 2 在此计划中仅列出任务骨架，进入该阶段时再展开为 TDD 细节。

### Task 2.1: `app/analyzer.py` 依赖分析
- `class AnalysisResult`：missing, version_mismatch, circular, backrefs（反依赖）, per_author
- `def analyze_mods(mods) -> AnalysisResult`（纯函数）
- 匹配规则：`latest` 匹配任意版本取最高；版本号不匹配 → VERSION_MISMATCH；无候选 → MISSING

### Task 2.2: 循环依赖检测
- `def find_cycles(mods) -> list[list[str]]`（DFS 找环）

### Task 2.3: 重复检测
- `def find_duplicates(mods) -> DuplicateReport`：同名 (creator, package) 多版本组 + hash_md5 完全相同的强重复

### Task 2.4: `app/preview.py` 预览图提取
- `def find_external_preview(var_path) -> Path | None`：同目录同名 .jpg/.jpeg/.png
- `def find_internal_preview(var_path) -> str | None`：zip 内 `Saves/scene/*.{jpg,jpeg,png}` 优先
- `def extract_preview_bytes(var_path, entry) -> bytes`
- 预览图写入 `get_preview_cache_dir()`（按 md5 命名），避免重复解压

---

# 阶段 3：PySide6 壳 + BridgeService 桥接层（大纲）

- `main.py`：QApplication、QMainWindow、单实例锁（QLockFile）、全局异常钩子写 crash log
- `app/bridge.py`：`class BridgeService(QObject)`，`@pyqtSlot` 实现 scan/get_mods/get_mod_detail/get_preview/get_analysis/get_duplicates/get_stats，`Signal` 发 scanProgress/scanFinished
- `select_directory()` slot：QFileDialog 选目录并持久化
- qrc 编译链：`pyrcc5/pyside6-rcc resources.qrc -o resources_rc.py`

# 阶段 4：前端 Web UI

### Task 4.1: 前端静态资源落地与 qrc 内嵌

**Files:**
- Create: `web/lib/vue.global.prod.js`（Vue3 全局构建，从 unpkg 下载，离线使用）
- Create: `web/lib/echarts.min.js`（ECharts 全局构建）
- Create: `web/lib/qwebchannel.js`（从 Qt qtwebchannel 仓库拉取，离线使用）
- Update: `resources.qrc`（注册 web/index.html + web/lib/*.js + web/app.js + web/style.css）
- Update: `web/index.html`（正式页面骨架，引入 lib 与 app 脚本）

**Step:**
- [ ] 1. 下载 Vue3 / ECharts / qwebchannel.js 到 `web/lib/`（离线校验存在）
- [ ] 2. 编写 `web/index.html` 骨架：顶部工具栏 + 视图切换 + 内容区占位
- [ ] 3. 更新 `resources.qrc`，`pyside6-rcc resources.qrc -o resources_rc.py` 编译
- [ ] 4. 验证：临时 HTML 加载 qrc 资源路径可访问（JS console 无 404）

### Task 4.2: QWebChannel 初始化与全局状态

**Files:**
- Create: `web/app.js`（Vue 应用根：channel/bridge 初始化、全局状态、错误兜底）
- Update: `web/index.html`

**Step:**
- [ ] 1. `new QWebChannel(qt.webChannelTransport, cb)` 建立 bridge 引用，暴露给 Vue
- [ ] 2. 初始化视图：先加载统计 → 列表；页面展示"初始化中"
- [ ] 3. 桥接失败（无 qt.webChannelTransport）时显示错误占位

### Task 4.3: 列表视图（卡片网格 + 搜索/筛选/排序）

**Files:**
- Create: `web/app.js`（列表状态与模板）
- Update: `web/style.css`

**Step:**
- [ ] 1. `get_mods(query, status, sort)` 渲染卡片网格：预览图（get_preview 异步加载）+ 作者/包名/版本/大小 + 状态角标（missing/mismatch/error/ok）
- [ ] 2. 搜索框（300ms 防抖）、状态筛选下拉、排序下拉
- [ ] 3. 空态 / 加载态 / 错误态
- [ ] 4. 冒烟：真实数据 16 mods 正确渲染

### Task 4.4: 详情抽屉

**Files:**
- Update: `web/app.js`、`web/style.css`

**Step:**
- [ ] 1. 点击卡片打开抽屉：`get_mod_detail(file_path)` 展示 meta 字段（作者/版本/许可证/描述/兼容 VAM 版本）
- [ ] 2. 依赖列表（状态着色，缺失红色）+ 反向依赖；点击依赖跳转对应卡片
- [ ] 3. 包内文件树（扁平列表，名称/大小）；预览图
- [ ] 4. 关闭/ESC 关闭；冒烟验证

### Task 4.5: 依赖图（ECharts graph）

**Files:**
- Create: `web/echarts-graph.js`（依赖图渲染模块）
- Update: `web/app.js`

**Step:**
- [ ] 1. `get_analysis()` → 节点（mod key，缺失依赖作为虚节点）+ 边（有依赖实线，缺失依赖红色虚线）
- [ ] 2. ECharts 力导向布局，点击节点高亮邻居，缩放/拖拽
- [ ] 3. 冒烟：真实数据 16 mods 图表渲染无 JS 错误

### Task 4.6: 重复检测 + 统计视图

**Files:**
- Update: `web/app.js`

**Step:**
- [ ] 1. 重复检测：`get_duplicates()` 分组展示（版本列表 + 强重复 md5 标记）
- [ ] 2. 统计：`get_stats()` 用 ECharts 渲染作者分布（柱状）+ 许可证分布（饼图）+ 内容类型分布（饼图）+ 总数
- [ ] 3. 冒烟验证

### Task 4.7: 顶部工具栏与端到端验收

**Files:**
- Update: `web/app.js`、`web/index.html`、`main.py`

**Step:**
- [ ] 1. 工具栏：重新扫描按钮（scan()）、进度条（scanProgress cur/total/msg）、选择目录（select_directory + get_source_dir 回显）
- [ ] 2. `main.py._load_page` 改为 `self.web.load(QUrl("qrc:/web/index.html"))`
- [ ] 3. 扫描完成后自动刷新统计与列表
- [ ] 4. 端到端冒烟：`tests/smoke_ui.py` 加载真实 qrc 页面，验证列表 16 mods + 扫描触发 + 无 JS 错误（4 次稳定）

# 阶段 5：打包分发

### Task 5.1: PyInstaller 打包配置

**Files:**
- Create: `mod-manager.spec`
- Update: `requirements.txt`（追加 pyinstaller）

**Step:**
- [ ] 1. 配置 spec：单文件（onefile）、`collect_all('PySide6')` 收集 Qt 插件与 QWebEngine 子进程、`.qrc` 已由 `resources_rc.py` 以源码形式随包（无需额外 add-data）
- [ ] 2. 入口 `main.py`，名称 `ModManager`，控制台窗口隐藏（`console=False`）
- [ ] 3. 排除不必要模块（达到体积与启动优化）

### Task 5.2: 单文件构建

**Step:**
- [ ] 1. `pyinstaller mod-manager.spec --noconfirm`
- [ ] 2. 验证产物 `dist/ModManager.exe` 存在且体积合理

### Task 5.3: 干净环境冒烟测试

**Step:**
- [ ] 1. 运行编译后的 exe，验证：窗口启动、扫描 16 个 var、列表渲染、依赖图、统计
- [ ] 2. 验证单实例锁（第二次启动退出）
- [ ] 3. 验证用户数据写入 `%LOCALAPPDATA%\ModManager\` 而非 exe 旁

### Task 5.4: README 与交付

**Files:**
- Create: `README.md`

**Step:**
- [ ] 1. 编写 README：功能特性、构建方法、运行说明、数据位置、常见问题（Qt WebEngine、单实例）
- [ ] 2. 最终全量 pytest 通过确认

---

## Self-Review 结果

- 设计覆盖：阶段 1 覆盖浏览数据源（扫描+缓存）；阶段 2 覆盖依赖/重复/预览；阶段 3/4 覆盖 UI 浏览搜索、详情、依赖图、统计、选目录；阶段 5 覆盖打包。✅
- 占位符检查：阶段 2-5 为有意保留的高层任务骨架，阶段 1 全部为精确代码+测试。✅
- 类型一致性：`ModInfo`/`Dependency` 字段、`Config.source_dir`、`ModDB.upsert/iter_mods/get_stale_fingerprints/remove_deleted/touch_scan/last_scan`、`Scanner.scan` 返回 `ScanResult`、`find_var_files` 签名在全计划一致。✅

## 执行交接

计划已保存。执行方式选择：
1. **Subagent-Driven（推荐）**：每个任务派新 subagent，任务间审查
2. **Inline Execution**：当前会话内用 executing-plans 批量执行，检查点审查