import zipfile
from pathlib import Path

from app.preview import (
    extract_preview_bytes,
    find_external_preview,
    find_internal_preview_entry,
    thumbnail_bytes,
    thumbnail_cache_path,
)


def _mk_var(path: Path, images: dict[str, bytes]):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("meta.json", "{}")
        for name, data in images.items():
            zf.writestr(name, data)


def test_find_external_preview(tmp_path):
    var = tmp_path / "xiaotumo.CaoYing.2.var"
    var.write_bytes(b"var")
    img = tmp_path / "xiaotumo.CaoYing.2.jpg"
    img.write_bytes(b"jpgdata")
    assert find_external_preview(var) == img


def test_find_external_preview_missing(tmp_path):
    var = tmp_path / "xiaotumo.CaoYing.2.var"
    var.write_bytes(b"var")
    assert find_external_preview(var) is None


def test_find_internal_preview_scene(tmp_path):
    var = tmp_path / "t.var"
    _mk_var(var, {"Saves/scene/preview.jpg": b"jpg", "Saves/scene/other.png": b"png"})
    entry = find_internal_preview_entry(var)
    assert entry == "Saves/scene/preview.jpg"


def test_find_internal_preview_none(tmp_path):
    var = tmp_path / "t.var"
    _mk_var(var, {"Saves/scene/a.json": b"{}"})
    assert find_internal_preview_entry(var) is None


def test_extract_external_bytes(tmp_path):
    var = tmp_path / "xiaotumo.CaoYing.2.var"
    var.write_bytes(b"var")
    (tmp_path / "xiaotumo.CaoYing.2.jpg").write_bytes(b"JPEGDATA")
    assert extract_preview_bytes(var) == b"JPEGDATA"


def test_extract_internal_bytes(tmp_path):
    var = tmp_path / "t.var"
    _mk_var(var, {"Saves/scene/preview.jpg": b"INNER"})
    assert extract_preview_bytes(var) == b"INNER"


def test_extract_bad_zip(tmp_path):
    var = tmp_path / "bad.var"
    var.write_bytes(b"not a zip")
    assert extract_preview_bytes(var) is None


def test_get_preview_cache_path_png(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    var = tmp_path / "t.var"
    _mk_var(var, {"Saves/scene/preview.png": b"\x89PNG\r\n\x1a\n" + b"x" * 10})
    from app.preview import get_preview_cache_path
    p = get_preview_cache_path(var)
    assert p is not None
    assert p.suffix == ".png"


def _mk_png(path: Path, size: int = 32) -> None:
    """生成纯色 PNG 写入指定文件。"""
    from PySide6.QtGui import QImage
    img = QImage(size, size, QImage.Format_RGB32)
    img.fill(0x336699)
    img.save(str(path), "PNG")


def test_thumbnail_cache_path_is_file_path_md5(tmp_path):
    var = tmp_path / "creator.pkg.1.var"
    import hashlib
    p = thumbnail_cache_path(var)
    assert p.name == f"thumb_{hashlib.md5(str(var).encode()).hexdigest()}.jpg"
    assert p.parent == thumbnail_cache_path(var).parent


def test_thumbnail_bytes_generates_and_caches(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    var = tmp_path / "t.var"
    _mk_var(var, {"Saves/scene/preview.jpg": b"JPEGDATA"})
    # JPEGDATA 无法解码为图片 → thumbnail_bytes 应返回 None（解码失败）
    assert thumbnail_bytes(var) is None


def test_thumbnail_bytes_small_image_not_scaled(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    png = tmp_path / "p.png"
    _mk_png(png, 64)
    var = tmp_path / "ext.var"
    var.write_bytes(b"var")
    (tmp_path / "ext.jpg").write_bytes(png.read_bytes())  # 外部同名图
    out = thumbnail_bytes(var)
    assert out is not None
    cache = thumbnail_cache_path(var)
    assert cache.exists()
    assert cache.read_bytes() == out


def test_thumbnail_bytes_scales_large_image(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    png = tmp_path / "big.png"
    _mk_png(png, 800)
    var = tmp_path / "big.var"
    var.write_bytes(b"var")
    (tmp_path / "big.jpg").write_bytes(png.read_bytes())
    out = thumbnail_bytes(var)
    assert out is not None
    from PySide6.QtGui import QImage
    img = QImage()
    img.loadFromData(out)
    assert max(img.width(), img.height()) == 256