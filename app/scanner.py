"""扫描引擎：枚举 .var，按 (size, mtime) 指纹增量解析 meta.json"""

import hashlib
from dataclasses import dataclass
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

    def set_progress_callback(self, cb: Callable[[ScanProgress], None]) -> None:
        self._cb = cb

    def _notify(self, cur: int, total: int, msg: str = "") -> None:
        if self._cb:
            self._cb(ScanProgress(cur, total, msg))

    def scan(self) -> ScanResult:
        src = self.config.source_dir
        root = Path(src)
        result = ScanResult()
        if not root.exists():
            self._notify(0, 0, f"目录不存在: {src}")
            return result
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
        ts = root.stat().st_mtime
        self.db.touch_scan(src, ts)
        self._notify(len(files), len(files), "完成")
        return result


def _md5(path: Path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()