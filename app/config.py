r"""配置管理：目录可手动指定，持久化到 %LOCALAPPDATA%\ModManager\config.json"""

import json
import os
from dataclasses import asdict, dataclass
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