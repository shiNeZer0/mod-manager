# MOD 列表文件夹支持（文件管理器式导航） 设计文档

日期：2026-08-18
状态：已批准

## 需求概述

- MOD 列表改为类似 Windows 文件管理器：当前目录下**文件夹在前、MOD 卡片在后**混合展示
- 点击文件夹 → 进入该文件夹；点击 MOD → 打开详情（原逻辑不变）
- 顶部**面包屑**路径条（各级可点）+ **向上**按钮返回上一级
- 空文件夹也显示（可进入，显示空态）
- 底部筛选面板（搜索/状态/排序/作者/兼容VAM）仅作用于**当前目录的直接 MOD**（不递归子目录）

## 后端（app/bridge.py）

### 抽取共用过滤排序 helper

```python
@staticmethod
def _filter_and_sort_mods(mods, query, status_filter, sort_key, author, vam_version) -> list
```

- 现有 `get_mods` 内 query/status/author/vam 过滤 + 排序逻辑迁入
- `get_mods` 重构为调用它（行为不变，测试不受影响）

### 新增 `get_dir_contents`

```python
@Slot(str, str, str, str, str, str, result=dict)
def get_dir_contents(self, dir_path, query, status_filter, sort_key, author, vam_version) -> dict
```

- `dir_path` 空/`"."` → `source_dir` 根；否则 `Path(source_dir)/dir_path`
- 校验 `resolve()` 位于 `source_dir` 内；越界/不存在 → 返回 `{"error": "..."}`，前端回退根目录
- `iterdir()` 枚举：
  - 目录 → `folders`（含空目录），`{name, rel_path}`
  - `.var` → 从 DB mod 记录匹配（`file_path == str(path)`）得 ModInfo → `_filter_and_sort_mods`
- 返回 `{"folders": [...], "mods": [...], "current": rel_path, "parent": rel_path|null}`

## 前端

### web/app.js

- `data` 新增 `currentDir: ""`、`folders: []`
- `loadMods()` → 调 `get_dir_contents(currentDir, query, status, sort, author, vam)`，填 `folders`+`mods`
- `openDir(folder)`：`currentDir = folder.rel_path` → 重载 + 滚动顶部 + 重置缩略图观察器
- `goUp()`：`currentDir = parent` → 重载
- 面包屑：`currentDir.split("/")` 拆分，根级可点回
- `loadInitial`/`onScanFinished`：重置 `currentDir=""` 后重载
- 筛选变化 → 重载当前目录
- 返回 `error` → 重置 `currentDir=""` 重载

### web/index.html

- 列表顶部加路径条：面包屑 + 「向上」按钮
- 卡片网格前渲染文件夹卡片（`@click="openDir"`）
- 空态：无文件夹且无 mod → 「此文件夹为空」

### web/style.css

- `.dir-path`（面包屑条）、`.folder-card`（文件夹卡片）

## 测试（tests/test_bridge.py）

- `get_dir_contents`：根/子目录内容、空文件夹返回、仅当前目录直接 mod（不含子目录 mod）、筛选只作用当前目录、排序、parent/current、越界路径 error
- `get_mods` 既有测试回归通过

## 验证

- `python -X utf8 -m pytest -q`（当前 71）
- `node --check web/app.js`；`pyside6-rcc resources.qrc -o resources_rc.py`
- 冒烟：面包屑导航、文件夹进入/返回、MOD 详情打开不变