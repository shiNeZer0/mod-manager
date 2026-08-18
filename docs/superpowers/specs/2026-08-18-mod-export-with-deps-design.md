# 详情面板导出（含依赖 → DEP 文件夹） 设计文档

日期：2026-08-18
状态：已批准

## 需求概述

- 详情抽屉新增「导出」按钮
- 导出当前 MOD 到用户选择的目标目录
- 同时导出其**全部递归依赖**（去重），依赖放入目标目录下的 `DEP` 文件夹
- 依赖匹配：与详情页依赖解析一致，同 `(creator, package)` 取**版本号最高**的文件
- 缺失（未安装）依赖不阻塞，写入导出汇总的警告列表
- 目标同名文件**直接覆盖**
- 完成反馈：原生 `QMessageBox` 汇总（复制文件数、目标路径、缺失/失败列表）

## 交互

```
┌─ 详情抽屉 ────────────────────────────────┐
│ VaM Package            [导出]      [×]    │ ← 头部新增「导出」按钮
│ ───────────────────────────────────────── │
│ 作者 / 版本 / …                            │
│ 依赖列表                                  │
└───────────────────────────────────────────┘
   ↓ 点「导出」
[系统文件夹选择框] → 选目标目录（取消则无副作用）
   ↓
复制: 主MOD → <target>/*.var
      依赖 → <target>/DEP/*.var
   ↓
[QMessageBox] 导出完成：已复制 N 个文件到 <target>
             缺失依赖：其他.BQ.latest 等 M 项
```

## 后端（app/bridge.py）

### 纯函数 `_resolve_export_files(file_path)`

```python
@staticmethod
def _resolve_export_files(mods, analysis, file_path)
    -> (main_path: str, dep_paths: list[str], missing_keys: list[str])
```

- `mods`：当前 source_dir 全量 ModInfo（`self._load_mods()`）
- `analysis`：`self._analysis()` 或独立解析
- BFS 收集依赖闭包：
  - 起始：`file_path` 对应的 ModInfo
  - 每步取该 mod 的 deps；对 `(dep.author, dep.package)` 在 mods 中找同名候选
  - 存在 → 选**最高版本**（与 analyzer `_vercmp` 同规则）→ 加入待复制集合与下一层 BFS
  - 不存在 → 记入 `missing_keys`
  - 循环安全：依赖自身已在集合中则跳过（天然去重、防环）
- 返回 `(main_path, dep_paths, missing_keys)`；依赖不含主 MOD 自身

### Slot `export_mod(file_path) -> str`

```python
@Slot(str, result=str)
def export_mod(self, file_path: str) -> str
```

1. 查找 ModInfo；不存在 → 返回 `"not_found"`，弹 `QMessageBox.warning`
2. `QFileDialog.getExistingDirectory(None, "选择导出目录", self._config.source_dir)`；取消 → 返回 `"cancelled"`
3. mkdir `target/DEP`；复制主MOD → `target/<name>`；依赖 → `target/DEP/<name>`（`shutil.copy2`，覆盖）
4. 单文件异常捕获，计入 `failed[]`
5. `QMessageBox.information` 汇总：
   - 已复制 N 个文件到 `<target>`
   - 缺失依赖列表（如 `dep.key` 若干，超长截断展示计数）
   - 失败文件列表（同截断）
6. 返回 `"ok"`

### 依赖「最高版本」选择

复用 analyzer 的版本比较规则，新增导出专用 helper（`analyzer.py`）：
- `pick_highest_version(candidates: Iterable[ModInfo]) -> ModInfo`
- 规则：非 parse_ok 跳过；`_vercmp(version_from_name)` 最大者

## 前端

- `web/index.html`：抽屉 `drawer-head` 内「×」旁加 `<button class="btn" @click="exportMod">导出</button>`
- `web/app.js`：
  ```js
  async exportMod() {
    if (!this.detail) return;
    await this.callBridge(this.bridge.export_mod, [this.detail.file_path]);
  }
  ```
  返回字符串忽略（反馈走原生弹窗）

## 测试（tests/test_bridge.py）

- `_resolve_export_files`（纯函数，不弹框）：
  - 直接依赖收集
  - 递归依赖（A→B→C）全部收齐
  - 环形依赖（A→B→A）不无限循环、去重
  - 同名多版本取最高版本文件路径
  - 缺失依赖进入 missing_keys，不进入 dep_paths
  - 主 MOD 不出现在 dep_paths
- `export_mod`（mock `QFileDialog.getExistingDirectory` 与 `QMessageBox`）：
  - 目标目录出现主MOD + DEP/ 依赖结构
  - 取消选择 → 返回 `"cancelled"` 且无副作用
  - 返回值 `"ok"`

## 验证

- `python -X utf8 -m pytest -q`（基线 62，新增约 8）
- `node --check web/app.js`
- `pyside6-rcc resources.qrc -o resources_rc.py`
- 冒烟：真目录点击导出 → 选目录 → 检查 DEP 结构