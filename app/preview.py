"""预览图提取：外部同名图片 + 包内内嵌预览图"""

import hashlib
import zipfile
from pathlib import Path

from app.config import get_preview_cache_dir

_IMAGE_EXTS = (".jpg", ".jpeg", ".png")


def find_external_preview(var_path: Path) -> Path | None:
    """同目录同名 .jpg/.jpeg/.png（大小写不敏感），返回第一个存在的。"""
    stem = var_path.stem
    for ext in _IMAGE_EXTS:
        for p in var_path.parent.glob(stem + ext):
            if p.suffix.lower() in _IMAGE_EXTS:
                return p
        # 也尝试任意大小写组合
        for p in var_path.parent.iterdir():
            if p.is_file() and p.stem.lower() == stem.lower() and p.suffix.lower() in _IMAGE_EXTS:
                return p
    return None


def find_internal_preview_entry(var_path: Path) -> str | None:
    """扫描 zip 条目，优先取 Saves/scene/*.{jpg,jpeg,png}，其次任一层级图片。返回条目路径。"""
    try:
        with zipfile.ZipFile(var_path, "r") as zf:
            names = zf.namelist()
    except (zipfile.BadZipFile, OSError):
        return None

    images = [n for n in names if Path(n).suffix.lower() in _IMAGE_EXTS and not n.startswith("meta.json")]
    if not images:
        return None
    # 优先 Saves/scene/ 目录，其次 jpg/jpeg（JPEG 通常为缩略图），最后其他
    def _rank(n: str) -> tuple:
        p = n.lower()
        is_jpeg = p.endswith((".jpg", ".jpeg"))
        if p.startswith("saves/scene/"):
            return (0, 0 if is_jpeg else 1, len(p), n)
        if p.count("/") > 0:
            return (1, 0 if is_jpeg else 1, len(p), n)
        return (2, 0 if is_jpeg else 1, len(p), n)
    images.sort(key=_rank)
    return images[0]


def extract_preview_bytes(var_path: Path, entry: str | None = None) -> bytes | None:
    """返回预览图字节：entry 给定则从包内提取，否则走外部同名文件或包内自动发现。"""
    if entry:
        try:
            with zipfile.ZipFile(var_path, "r") as zf:
                return zf.read(entry)
        except (zipfile.BadZipFile, OSError, KeyError):
            return None
    external = find_external_preview(var_path)
    if external:
        try:
            return external.read_bytes()
        except OSError:
            return None
    entry = find_internal_preview_entry(var_path)
    if entry:
        return extract_preview_bytes(var_path, entry)
    return None


def get_preview_cache_path(var_path: Path) -> Path | None:
    """按内容 md5 命名的缓存文件路径；返回 None 表示无法提取。缓存不存在时返回路径但不写入。"""
    data = extract_preview_bytes(var_path)
    if data is None:
        return None
    cache_dir = get_preview_cache_dir()
    md5 = hashlib.md5(data).hexdigest()
    ext = ".jpg"
    # 尝试从字节头部嗅探格式（简化：仅根据魔数）
    if data.startswith(b"\x89PNG"):
        ext = ".png"
    return cache_dir / f"{md5}{ext}"


_THUMB_MAX_EDGE = 256
_THUMB_QUALITY = 82


def thumbnail_cache_path(var_path: Path) -> Path:
    """缩略图缓存路径（按 file_path 命名，可被 DB 记录反查，便于清理）。"""
    digest = hashlib.md5(str(var_path).encode("utf-8")).hexdigest()
    return get_preview_cache_dir() / f"thumb_{digest}.jpg"


def thumbnail_bytes(var_path: Path) -> bytes | None:
    """返回缩略图 JPEG 字节并写入缓存；无预览图或解码失败返回 None。"""
    data = extract_preview_bytes(var_path)
    if not data:
        return None
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
    from PySide6.QtGui import QImage

    img = QImage()
    if not img.loadFromData(data):
        return None
    if img.width() <= 0 or img.height() <= 0:
        return None
    if img.width() > _THUMB_MAX_EDGE or img.height() > _THUMB_MAX_EDGE:
        img = img.scaled(
            _THUMB_MAX_EDGE, _THUMB_MAX_EDGE,
            Qt.KeepAspectRatio, Qt.SmoothTransformation,
        )
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    if not img.save(buf, "JPG", _THUMB_QUALITY):
        return None
    out = bytes(buf.data())
    buf.close()
    if out:
        try:
            thumbnail_cache_path(var_path).write_bytes(out)
        except OSError:
            pass  # 缓存写入失败不影响本次返回
    return out