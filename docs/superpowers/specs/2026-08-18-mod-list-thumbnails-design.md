# 2026-08-18 Mod 列表缩略图 + 手动缓存清理 设计

## 目标

1. Mod 列表卡片显示预览缩略图（现状：`loadPreviews()` 的 `slice(0, 12)` 只给前 12 个加载，上千个 mod 时其余显示文字占位符）。
2. 新增手动清理功能：检测数据库记录对应磁盘文件是否存在，不存在则删除整行 DB 记录 + 缩略图缓存。

## 方案决策

- 缩略图缓存按 `file_path` 命名：`thumb_<md5(file_path)>.jpg`，存 `get_preview_cache_dir()`。DB 记录经 `file_path` 可反查缩略图。
- 前端 IntersectionObserver 懒加载，滚动到哪加载哪。
- 清理范围：**所有** source_dir 的 DB 记录；删除**整行**记录。
- 后端用 `PySide6.QtGui.QImage` 缩放（无 PIL），最长边 256px，JPEG 质量 ~82。
- 详情页全图 `get_preview` 保持不变。

## 变更文件

| 文件 | 改动 |
|---|---|
| `app/preview.py` | `+thumbnail_cache_path()`、`+thumbnail_bytes()`（QImage 缩放 + 写缓存） |
| `app/db.py` | `+iter_all_mods()`（跨 source_dir）、`+delete_mod()`（按主键删整行） |
| `app/bridge.py` | `+get_preview_thumb()`、`+cleanup_cache()` |
| `web/app.js` | 懒加载重写 `loadPreviews` + `cleanupCache()` |
| `web/index.html` | 工具栏清理按钮 + img `loading="lazy"` `decoding="async"` |
| `resources_rc.py` | 重编译 |
| `tests/` | 缩略图缓存/清理用例 |

## 清理逻辑

```
① 遍历全部 DB 记录（所有 source_dir）
     file_path 磁盘上不存在 ?
       → db.delete_mod(source_dir, file_path)   # 整行
       → 删 thumb_<md5(file_path)>.jpg
② 遍历 previews\thumb_*.jpg
     对应的 file_path 不在任何 DB 记录中 ?
       → 删孤儿缩略图（历史残留兜底）
返回 {removed_records, removed_thumbs}
```

## UI 入口

工具栏加「清理缓存」按钮 → 调 `cleanup_cache` → 提示"已清理 N 条记录 / M 张缩略图"。

## 验证

- pytest：缩略图生成/缓存命中/尺寸；清理=记录删除+缩略图删除、跨 source_dir、孤儿兜底。
- 冒烟：懒加载滚动逐卡出图 + 清理后磁盘/DB 一致性。
