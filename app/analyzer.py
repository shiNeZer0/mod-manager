"""依赖分析、循环检测与重复检测（纯函数，输入 ModInfo 列表，输出分析结果）"""

from dataclasses import dataclass, field
from typing import Iterable

from app.models import ModInfo


@dataclass
class DependencyCheck:
    key: str                       # 依赖键 "author.package.version"
    author: str
    package: str
    version_spec: str
    status: str = ""
    found_versions: list[str] = field(default_factory=list)


@dataclass
class ModAnalysis:
    key: str                       # "creator.package"
    file_path: str
    deps: list[DependencyCheck] = field(default_factory=list)
    backrefs: list[str] = field(default_factory=list)

    @property
    def missing_count(self) -> int:
        return sum(1 for d in self.deps if d.status == "missing")

    @property
    def mismatch_count(self) -> int:
        return sum(1 for d in self.deps if d.status == "version_mismatch")


@dataclass
class AnalysisResult:
    by_mod: dict[str, ModAnalysis] = field(default_factory=dict)
    cycles: list[list[str]] = field(default_factory=list)
    per_author: dict[str, int] = field(default_factory=dict)

    @property
    def missing_total(self) -> int:
        return sum(a.missing_count for a in self.by_mod.values())

    @property
    def mismatch_total(self) -> int:
        return sum(a.mismatch_count for a in self.by_mod.values())


def _mod_key(m: ModInfo) -> str:
    return f"{m.creator}.{m.package}"


def _index_mods(mods: Iterable[ModInfo]):
    """按 (creator, package) 建立索引。返回 {key: ModInfo}，同键取版本最高者。"""
    index: dict[tuple[str, str], ModInfo] = {}
    for m in mods:
        if not m.parse_ok:
            continue
        cur = index.get((m.creator, m.package))
        if cur is None or _vercmp(m.version_from_name, cur.version_from_name) > 0:
            index[(m.creator, m.package)] = m
    return index


def _vercmp(a: str, b: str) -> int:
    """版本号比较：纯数字段按数值，混合段按字符串。a>b 返回正数。"""
    if a == b:
        return 0
    try:
        return (float(a) > float(b)) - (float(a) < float(b))
    except ValueError:
        # "latest" 视为最低
        if a == "latest":
            return -1
        if b == "latest":
            return 1
        return (a > b) - (a < b)


def _found_versions(mods: Iterable[ModInfo]) -> list[str]:
    return sorted({m.version or m.version_from_name or "" for m in mods}, key=lambda v: (_vercmp(v, "") == 0, v))


def pick_highest_version(candidates: Iterable[ModInfo]) -> ModInfo | None:
    """同 (creator, package) 候选里取版本号最高者（与 _index_mods 同规则）。"""
    best: ModInfo | None = None
    for m in candidates:
        if not m.parse_ok:
            continue
        if best is None or _vercmp(m.version_from_name, best.version_from_name) > 0:
            best = m
    return best


def analyze_mods(mods: Iterable[ModInfo]) -> AnalysisResult:
    """主分析入口：依赖匹配 + 反向依赖 + 循环检测 + 作者统计。"""
    mod_list = [m for m in mods if m.parse_ok]
    index = _index_mods(mod_list)
    result = AnalysisResult()

    # 反向依赖索引：dep 目标 author.package（字符串）-> 引用它的 mod key
    backref_index: dict[str, list[str]] = {}
    # 依赖图邻接表（用于循环检测），节点为 mod key
    adj: dict[str, list[str]] = {}

    for m in mod_list:
        key = _mod_key(m)
        result.per_author[m.creator] = result.per_author.get(m.creator, 0) + 1
        target_mods = index.get((m.creator, m.package))
        analysis_key = key
        if target_mods is not None and _mod_key(target_mods) != key:
            analysis_key = _mod_key(target_mods)
        analysis = result.by_mod.get(analysis_key) or ModAnalysis(key=analysis_key, file_path=m.file_path)
        result.by_mod[analysis_key] = analysis
        adj.setdefault(analysis_key, [])

        for dep in m.deps:
            dep_key = (dep.author, dep.package)
            cands = [x for x in mod_list if (x.creator, x.package) == dep_key]
            check = DependencyCheck(
                key=dep.key, author=dep.author, package=dep.package,
                version_spec=dep.version_spec,
            )
            if not cands:
                check.status = "missing"
            else:
                check.found_versions = _found_versions(cands)
                versions = {c.version or c.version_from_name or "" for c in cands}
                if dep.version_spec == "latest" or dep.version_spec in versions:
                    check.status = "satisfied"
                else:
                    check.status = "version_mismatch"
            analysis.deps.append(check)

            # 依赖目标存在时建立图边与反向引用
            if cands:
                target_key = _mod_key(index[(dep.author, dep.package)])
                if target_key not in adj[analysis_key]:
                    adj[analysis_key].append(target_key)
                if analysis_key not in backref_index.setdefault(f"{dep.author}.{dep.package}", []):
                    backref_index[f"{dep.author}.{dep.package}"].append(analysis_key)

    for key, analysis in result.by_mod.items():
        if key in backref_index:
            analysis.backrefs = backref_index[key]

    result.cycles = _find_cycles(adj)
    return result


def _find_cycles(adj: dict[str, list[str]]) -> list[list[str]]:
    """DFS 从每个起点找回到自身的路径，即依赖环。返回环路径列表（去重）。"""
    cycles: list[list[str]] = []
    seen_starts: set[str] = set()

    for start in adj:
        if start in seen_starts:
            continue
        found_here: set[tuple] = set()
        # 栈元素: (当前节点, 累计路径, 路径节点集合)
        stack = [(start, [start], frozenset([start]))]
        while stack:
            node, path, pathset = stack.pop()
            for nxt in adj.get(node, []):
                if nxt == start:
                    cycle = path + [start]
                    cyc_key = tuple(cycle)
                    if cyc_key not in found_here:
                        found_here.add(cyc_key)
                        cycles.append(cycle)
                elif nxt not in pathset:
                    stack.append((nxt, path + [nxt], pathset | {nxt}))
        if found_here:
            seen_starts.add(start)
    return cycles


@dataclass
class DuplicateGroup:
    key: str                    # "creator.package"
    mods: list[ModInfo] = field(default_factory=list)
    strong_duplicates: list[tuple[ModInfo, ModInfo]] = field(default_factory=list)
    is_strong: bool = False     # 组内存在 md5 完全相同的文件

    @property
    def version_list(self) -> list[str]:
        return [m.version or m.version_from_name or "" for m in self.mods]


def find_duplicates(mods: Iterable[ModInfo]) -> list[DuplicateGroup]:
    """重复检测：同名 (creator, package) 多版本归组；md5 相同标记强重复。"""
    groups: dict[str, list[ModInfo]] = {}
    for m in mods:
        if not m.parse_ok:
            continue
        groups.setdefault(_mod_key(m), []).append(m)

    result: list[DuplicateGroup] = []
    for key, items in groups.items():
        if len(items) < 2:
            continue
        group = DuplicateGroup(key=key, mods=items)
        # md5 相同的强重复
        by_md5: dict[str, list[ModInfo]] = {}
        for m in items:
            if m.hash_md5:
                by_md5.setdefault(m.hash_md5, []).append(m)
        strong_pairs = []
        for md5, same in by_md5.items():
            if len(same) >= 2:
                group.is_strong = True
                for i in range(len(same)):
                    for j in range(i + 1, len(same)):
                        strong_pairs.append((same[i], same[j]))
        group.strong_duplicates = strong_pairs
        result.append(group)

    # 按包名排序，便于稳定展示
    result.sort(key=lambda g: g.key)
    return result