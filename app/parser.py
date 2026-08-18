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
        creator, package = _fallback_name(stem, mod.package)
        mod.creator, mod.package = creator, package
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