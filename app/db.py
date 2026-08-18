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


def _dep_to_dict(d: Dependency) -> dict:
    return {
        "key": d.key, "author": d.author, "package": d.package,
        "version_spec": d.version_spec, "license": d.license,
        "nested": [_dep_to_dict(n) for n in d.nested],
    }


def _deps_to_json(deps: list[Dependency]) -> str:
    return json.dumps([_dep_to_dict(d) for d in deps], ensure_ascii=False)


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
            yield self._row_to_mod(r)

    def iter_all_mods(self):
        """遍历全部 source_dir 的记录，产出 (source_dir, ModInfo)。供全局清理。"""
        rows = self._conn.execute(f"SELECT {self._COLS} FROM mods").fetchall()
        for r in rows:
            yield r["source_dir"], self._row_to_mod(r)

    @staticmethod
    def _row_to_mod(r) -> ModInfo:
        return ModInfo(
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

    def delete_mod(self, source_dir: str, file_path: str) -> None:
        """按主键 (source_dir, file_path) 删除整行记录。"""
        self._conn.execute(
            "DELETE FROM mods WHERE source_dir=? AND file_path=?", (source_dir, file_path)
        )
        self._conn.commit()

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