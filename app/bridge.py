"""BridgeService：向 JS 前端暴露的 QObject 桥接层。

通过 QWebChannel 注册给前端调用。扫描在后台线程执行，避免阻塞 UI；
数据查询在主线程直接读 SQLite（已落盘），保证线程安全。
"""

import base64
import shutil
import zipfile
from pathlib import Path

from PySide6.QtCore import QObject, QThread, QTimer, Signal, Slot

from app.analyzer import analyze_mods, find_duplicates, pick_highest_version
from app.config import Config
from app.db import ModDB
from app.preview import extract_preview_bytes, thumbnail_bytes, thumbnail_cache_path
from app.scanner import Scanner, ScanResult


# 筛选项哨兵值：表示「字段为空」的筛选（避免与真实作者名「未知」冲突）
UNKNOWN_FILTER = "__unknown__"


def _mod_dict(m) -> dict:
    """ModInfo → JSON 兼容 dict，供前端渲染。"""
    return {
        "file_path": m.file_path,
        "file_name": m.file_name,
        "size_bytes": m.size_bytes,
        "creator": m.creator,
        "package": m.package,
        "version": m.version,
        "version_from_name": m.version_from_name,
        "license_type": m.license_type,
        "description": m.description,
        "content_list": m.content_list,
        "vam_version": m.vam_version,
        "has_meta": m.has_meta,
        "parse_ok": m.parse_ok,
        "error": m.error,
        "internal_preview": m.internal_preview,
        "external_preview": m.external_preview,
    }


class _ScanWorker(QThread):
    """后台扫描线程：独立数据库连接，避免跨线程访问 sqlite。"""

    progress = Signal(int, int, str)
    finished_scan = Signal(object)

    def __init__(self, cfg: Config, db_path: Path, recursive: bool, parent=None):
        super().__init__(parent)
        self._cfg = cfg
        self._db_path = db_path
        self._recursive = recursive

    def run(self):
        db = ModDB(self._db_path)
        sc = Scanner(self._cfg, db)
        sc.set_progress_callback(lambda p: self.progress.emit(p.cur, p.total, p.msg))
        result = sc.scan()
        db.close()
        self.finished_scan.emit(result)


class BridgeService(QObject):
    scanProgress = Signal(int, int, str)
    scanFinished = Signal()

    def __init__(self, config: Config | None = None, db: ModDB | None = None, parent=None):
        super().__init__(parent)
        self._config = config or Config().load()
        self._db = db or ModDB()
        self._analysis_cache = None
        self._filter_options_cache = None
        self._worker: _ScanWorker | None = None
        self._config.scan_subdirs = True

    def _invalidate_caches(self) -> None:
        """扫描/清理后失效依赖分析与筛选选项缓存。"""
        self._analysis_cache = None
        self._filter_options_cache = None

    # ---------- 扫描 ----------

    @Slot()
    def scan(self):
        """后台线程增量扫描；进度经 scanProgress 信号，完成发 scanFinished。"""
        if self._worker is not None and self._worker.isRunning():
            return
        self._invalidate_caches()
        self._worker = _ScanWorker(
            self._config, self._db.db_path, self._config.scan_subdirs, self
        )
        self._worker.progress.connect(self.scanProgress)
        # 注意：必须用 lambda 包装而非直接 connect(bound method)。
        # PySide6 中 connect(bound method) 会生成带 receiver 的槽，在跨线程
        # queued connection 下会走 QMetaObject::invokeMethod 路径；而 QWebChannel
        # 对信号转发依赖内部 handler 注册，经实测直接连接类方法时 scanFinished
        # 无法送达前端。lambda 包装（普通函数槽）可稳定转发。
        self._worker.finished_scan.connect(lambda r: self._on_scan_done(r))
        self._worker.start()

    def _on_scan_done(self, result: ScanResult) -> None:
        # 由 worker 线程的 finished_scan 经队列派发到主线程。
        # 延迟 250ms 发射，确保前端已完成 scanFinished 订阅注册
        #（QWebChannel 的信号捕获依赖订阅消息已被主线程处理）。
        QTimer.singleShot(250, self.scanFinished.emit)

    def scan_sync(self) -> ScanResult:
        """同步扫描（供测试与内部使用）。"""
        self._invalidate_caches()
        return Scanner(self._config, self._db).scan()

    # ---------- 数据查询 ----------

    def _load_mods(self):
        return list(self._db.iter_mods(self._config.source_dir))

    def _analysis(self):
        if self._analysis_cache is None:
            self._analysis_cache = analyze_mods(self._load_mods())
        return self._analysis_cache

    def _filter_and_sort_mods(self, mods, query, status_filter, sort_key,
                              author="", vam_version="") -> list:
        """对 ModInfo 列表应用筛选（query/status/author/vam）与排序，返回 _mod_dict 列表。"""
        analysis = self._analysis()
        q = (query or "").strip().lower()
        status_filter = status_filter or "all"

        def _matches_filter(value: str | None, filter_val: str) -> bool:
            if not filter_val:
                return True
            if filter_val == UNKNOWN_FILTER:
                return not value
            return value == filter_val

        out = []
        for m in mods:
            if q and q not in m.creator.lower() and q not in m.package.lower() \
                    and q not in m.file_name.lower():
                continue
            if not _matches_filter(m.creator, author):
                continue
            if not _matches_filter(m.vam_version, vam_version):
                continue
            status = self._mod_status(m, analysis)
            if status_filter != "all" and status != status_filter:
                continue
            d = _mod_dict(m)
            d["status"] = status
            out.append(d)

        if sort_key == "size":
            out.sort(key=lambda x: x["size_bytes"], reverse=True)
        elif sort_key == "creator":
            out.sort(key=lambda x: (x["creator"].lower(), x["package"].lower()))
        else:
            out.sort(key=lambda x: (x["creator"].lower(), x["package"].lower(), x["version_from_name"]))
        return out

    @Slot(str, str, str, str, str, result=list)
    def get_mods(self, query: str, status_filter: str, sort_key: str,
                 author: str = "", vam_version: str = ""):
        """列表查询（全量，跨目录）。query 匹配 creator/package/file_name；
        status 支持 all/missing/mismatch/error；author/vam_version 精确匹配（__unknown__ 表示空）。"""
        return self._filter_and_sort_mods(
            self._load_mods(), query, status_filter, sort_key, author, vam_version)

    @Slot(str, str, str, str, str, str, result=dict)
    def get_dir_contents(self, dir_path: str, query: str, status_filter: str,
                         sort_key: str, author: str = "", vam_version: str = ""):
        """目录浏览：返回 dir_path 下的文件夹与直接 MOD（筛选仅作用当前目录）。

        dir_path 空/'.' 表示 source_dir 根。越界/不存在返回 {"error": ...}。
        """
        root = Path(self._config.source_dir)
        dir_path = (dir_path or "").strip()
        cur = root if dir_path in ("", ".") else root / dir_path
        try:
            resolved = cur.resolve()
        except OSError:
            return {"error": "目录不存在"}
        if resolved != root.resolve() and root.resolve() not in resolved.parents:
            return {"error": "目录越界"}
        if not cur.is_dir():
            return {"error": "目录不存在"}

        # DB mod 索引：file_path → ModInfo（供匹配当前目录直接 var）
        mods_by_path = {}
        for m in self._load_mods():
            mods_by_path[m.file_path] = m

        folders = []
        direct_mods = []
        try:
            for entry in cur.iterdir():
                if entry.is_dir():
                    rel = str(entry.relative_to(root)).replace("\\", "/")
                    folders.append({"name": entry.name, "rel_path": rel})
                elif entry.suffix.lower() == ".var":
                    m = mods_by_path.get(str(entry))
                    if m is not None:
                        direct_mods.append(m)
        except OSError:
            return {"error": "目录读取失败"}

        folders.sort(key=lambda f: f["name"].lower())
        mods = self._filter_and_sort_mods(
            direct_mods, query, status_filter, sort_key, author, vam_version)

        parent = None
        if resolved != root.resolve():
            rel = str(cur.parent.relative_to(root)).replace("\\", "/")
            parent = "" if rel in ("", ".") else rel
        return {
            "folders": folders,
            "mods": mods,
            "current": dir_path or "",
            "parent": parent,
        }

    @Slot(result=dict)
    def get_filter_options(self) -> dict:
        """筛选下拉选项：跨 source_dir 全量去重作者与兼容VAM 版本。空值不入选项。"""
        if self._filter_options_cache is not None:
            return self._filter_options_cache
        authors = set()
        versions = set()
        for _, m in self._db.iter_all_mods():
            if m.creator:
                authors.add(m.creator)
            if m.vam_version:
                versions.add(m.vam_version)
        self._filter_options_cache = {
            "authors": sorted(authors),
            "vam_versions": sorted(versions),
        }
        return self._filter_options_cache

    @staticmethod
    def _mod_status(m, analysis) -> str:
        if not m.parse_ok:
            return "error"
        a = analysis.by_mod.get(f"{m.creator}.{m.package}")
        if a:
            if a.missing_count:
                return "missing"
            if a.mismatch_count:
                return "mismatch"
        return "ok"

    @Slot(str, result=dict)
    def get_mod_detail(self, file_path: str) -> dict:
        """详情：完整字段 + 依赖展开（含状态）+ 包内文件树 + 预览标记。"""
        mods = self._load_mods()
        m = next((x for x in mods if x.file_path == file_path), None)
        if m is None:
            return {}
        d = _mod_dict(m)
        analysis = self._analysis()
        a = analysis.by_mod.get(f"{m.creator}.{m.package}")
        deps = []
        if a:
            for dep in a.deps:
                deps.append({
                    "key": dep.key, "author": dep.author, "package": dep.package,
                    "version_spec": dep.version_spec, "status": dep.status,
                    "found_versions": dep.found_versions,
                })
            d["backrefs"] = a.backrefs
        d["deps"] = deps
        d["file_tree"] = _zip_file_tree(Path(m.file_path))
        d["has_preview"] = extract_preview_bytes(Path(m.file_path)) is not None
        return d

    @staticmethod
    def _resolve_export_files(mods, file_path: str) -> tuple[str, list[str], list[str]]:
        """解析导出清单：主文件 + 全部递归依赖（去重、最高版本）+ 缺失依赖键。

        mods 为全量 ModInfo 列表；file_path 为主 MOD 路径。
        返回 (main_path, dep_paths, missing_keys)。纯函数，不触碰文件系统/对话框。
        """
        main = next((m for m in mods if m.file_path == file_path), None)
        if main is None:
            return file_path, [], []
        # 按 (creator, package) 索引候选，用于最高版本解析
        by_key: dict[tuple[str, str], list] = {}
        for m in mods:
            if not m.parse_ok:
                continue
            by_key.setdefault((m.creator, m.package), []).append(m)

        dep_paths: list[str] = []
        missing_keys: list[str] = []
        visited: set[tuple[str, str]] = set()
        queue = [(main.creator, main.package)]
        while queue:
            creator, package = queue.pop(0)
            if (creator, package) in visited:
                continue
            visited.add((creator, package))
            cur = pick_highest_version(by_key.get((creator, package), []))
            if cur is None:
                continue
            for dep in cur.deps:
                dep_key = (dep.author, dep.package)
                cands = by_key.get(dep_key)
                if not cands:
                    missing_keys.append(dep.key)
                    continue
                target = pick_highest_version(cands)
                if target is None:
                    missing_keys.append(dep.key)
                    continue
                if target.file_path not in dep_paths:
                    dep_paths.append(target.file_path)
                if dep_key not in visited:
                    queue.append(dep_key)
        return main.file_path, dep_paths, missing_keys

    @Slot(str, result=str)
    def export_mod(self, file_path: str) -> str:
        """导出主 MOD 与全部递归依赖（依赖放 <目标>/DEP/），弹原生反馈框。

        返回 "ok" / "cancelled" / "not_found"。
        """
        from PySide6.QtWidgets import QFileDialog, QMessageBox

        mods = self._load_mods()
        main = next((m for m in mods if m.file_path == file_path), None)
        if main is None:
            QMessageBox.warning(None, "导出失败", "未找到该 MOD 记录。")
            return "not_found"

        main_path, dep_paths, missing_keys = self._resolve_export_files(mods, file_path)
        target = QFileDialog.getExistingDirectory(
            None, "选择导出目录", self._config.source_dir or "")
        if not target:
            return "cancelled"
        target_path = Path(target)
        dep_dir = target_path / "DEP"
        dep_dir.mkdir(parents=True, exist_ok=True)

        copied = 0
        failed = []
        for src, dest_dir in [(Path(main_path), target_path), *[(Path(p), dep_dir) for p in dep_paths]]:
            try:
                shutil.copy2(src, dest_dir / src.name)
                copied += 1
            except OSError as e:
                failed.append(f"{src.name}（{e}）")

        lines = [f"已复制 {copied} 个文件到 {target_path}"]
        if missing_keys:
            shown = missing_keys[:10]
            lines.append("缺失依赖（未导出）：" + "、" .join(shown)
                         + (f"…等 {len(missing_keys)} 项" if len(missing_keys) > 10 else ""))
        if failed:
            shown = failed[:5]
            lines.append("失败：" + "、" .join(shown)
                         + (f"…等 {len(failed)} 项" if len(failed) > 5 else ""))
        QMessageBox.information(None, "导出完成", "\n".join(lines))
        return "ok"

    @Slot(str, result=str)
    def get_preview(self, file_path: str) -> str:
        """预览图 base64 data URL；无则返回空串。"""
        data = extract_preview_bytes(Path(file_path))
        if not data:
            return ""
        if data.startswith(b"\x89PNG"):
            mime = "image/png"
        else:
            mime = "image/jpeg"
        return f"data:{mime};base64,{base64.b64encode(data).decode()}"

    @Slot(str, result=str)
    def get_preview_thumb(self, file_path: str) -> str:
        """列表缩略图 base64 data URL；命中本地缓存直接返回，否则提取并生成缓存。"""
        cache = thumbnail_cache_path(Path(file_path))
        if cache.exists():
            data = cache.read_bytes()
        else:
            data = thumbnail_bytes(Path(file_path))
        if not data:
            return ""
        return f"data:image/jpeg;base64,{base64.b64encode(data).decode()}"

    @Slot(result=dict)
    def cleanup_cache(self) -> dict:
        """手动清理：删除磁盘上已不存在的 mod 的整行 DB 记录 + 对应缩略图，并兜底孤儿缩略图。"""
        from app.config import get_preview_cache_dir
        removed_records = 0
        removed_thumbs = 0

        # ① 遍历所有 source_dir 的记录，磁盘文件已不存在的整行删除 + 删缩略图
        alive_paths = set()
        for source_dir, m in self._db.iter_all_mods():
            if Path(m.file_path).exists():
                alive_paths.add(m.file_path)
                continue
            self._db.delete_mod(source_dir, m.file_path)
            removed_records += 1
            thumb = thumbnail_cache_path(Path(m.file_path))
            if thumb.exists():
                thumb.unlink()
                removed_thumbs += 1

        # ② 孤儿缩略图兜底：缩略图对应的 file_path 已不在任何 DB 记录中
        cache_dir = get_preview_cache_dir()
        if cache_dir.is_dir():
            alive_thumbs = {thumbnail_cache_path(Path(p)).name for p in alive_paths}
            for f in cache_dir.glob("thumb_*.jpg"):
                if f.name not in alive_thumbs:
                    f.unlink()
                    removed_thumbs += 1

        self._invalidate_caches()
        return {"removed_records": removed_records, "removed_thumbs": removed_thumbs}

    @Slot(str, result=dict)
    def get_mod_dependency_graph(self, file_path: str) -> dict:
        """当前 mod 的依赖子树：以该 mod 为根递归展开可达依赖（缺失=虚节点）。"""
        mods = self._load_mods()
        main = next((m for m in mods if m.file_path == file_path), None)
        if main is None:
            return {"nodes": [], "edges": []}
        # 按 (creator, package) 索引候选，用于最高版本解析
        by_key: dict[tuple[str, str], list] = {}
        for m in mods:
            if not m.parse_ok:
                continue
            by_key.setdefault((m.creator, m.package), []).append(m)

        nodes: dict[str, dict] = {}
        edges = []
        visited: set[tuple[str, str]] = set()
        queue = [(main.creator, main.package)]
        while queue:
            creator, package = queue.pop(0)
            if (creator, package) in visited:
                continue
            visited.add((creator, package))
            cur = pick_highest_version(by_key.get((creator, package), []))
            if cur is None:
                continue
            key = f"{creator}.{package}"
            nodes.setdefault(key, {"name": key, "file_path": cur.file_path, "is_missing": False})
            for dep in cur.deps:
                dep_key = (dep.author, dep.package)
                cands = by_key.get(dep_key)
                if not cands:
                    target_name = dep.key
                    nodes.setdefault(target_name, {"name": target_name, "is_missing": True})
                    edges.append({"source": key, "target": target_name, "status": "missing"})
                    continue
                target = pick_highest_version(cands)
                if target is None:
                    target_name = dep.key
                    nodes.setdefault(target_name, {"name": target_name, "is_missing": True})
                    edges.append({"source": key, "target": target_name, "status": "missing"})
                    continue
                target_key = f"{dep.author}.{dep.package}"
                nodes.setdefault(target_key, {
                    "name": target_key, "file_path": target.file_path, "is_missing": False,
                })
                versions = {c.version or c.version_from_name or "" for c in cands}
                status = ("satisfied" if dep.version_spec == "latest"
                          or dep.version_spec in versions else "mismatch")
                edges.append({"source": key, "target": target_key, "status": status})
                if dep_key not in visited:
                    queue.append(dep_key)
        return {"nodes": list(nodes.values()), "edges": edges}

    @Slot(result=list)
    def get_duplicates(self) -> list:
        """重复检测：版本组 + 强重复。"""
        groups = find_duplicates(self._load_mods())
        out = []
        for g in groups:
            out.append({
                "key": g.key,
                "is_strong": g.is_strong,
                "mods": [_mod_dict(m) for m in g.mods],
            })
        return out

    @Slot(result=dict)
    def get_stats(self) -> dict:
        """统计：作者分布、许可证分布、内容类型分布。"""
        mods = self._load_mods()
        from collections import Counter
        author = Counter(m.creator for m in mods)
        license_ = Counter(m.license_type or "未知" for m in mods)
        content = Counter(c for m in mods for c in m.content_list)
        return {
            "total": len(mods),
            "authors": dict(sorted(author.items(), key=lambda x: -x[1])),
            "licenses": dict(license_),
            "content": dict(content),
        }

    @Slot(str)
    def select_directory(self, path: str):
        """保存新的收藏目录（前端从 QFileDialog 拿到路径后回传）。"""
        if path and Path(path).is_dir():
            self._config.source_dir = path
            self._config.save()
            self._invalidate_caches()

    @Slot(result=str)
    def get_source_dir(self) -> str:
        return self._config.source_dir

    @Slot(result=str)
    def choose_directory_dialog(self) -> str:
        """弹原生目录选择对话框，返回所选路径（取消返回空串）。"""
        from PySide6.QtWidgets import QFileDialog
        path = QFileDialog.getExistingDirectory(
            None, "选择收藏目录", self._config.source_dir or "")
        if path:
            self.select_directory(path)
        return path or ""


def _zip_file_tree(var_path: Path) -> list:
    """包内文件树（扁平列表，含路径/大小），供详情页展示。"""
    try:
        with zipfile.ZipFile(var_path, "r") as zf:
            return [{"name": i.filename, "size": i.file_size} for i in zf.infolist()]
    except (zipfile.BadZipFile, OSError):
        return []