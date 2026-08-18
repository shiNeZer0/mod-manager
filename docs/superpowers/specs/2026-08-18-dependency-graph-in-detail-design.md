# 依赖图迁移到 mod 详情（替代依赖列表） 设计文档

日期：2026-08-18
状态：已批准

## 需求概述

- 移除全局「依赖图」页面（视图 tab、section、"重新加载"按钮）
- 详情抽屉的「依赖」区块由列表改为 ECharts 依赖子树图
- 图范围：以当前 mod 为根、递归展开可达依赖子树，缺失依赖用红色虚节点
- 保留「被引用」「包内文件」区块
- 图中已安装依赖节点可点击跳转到对应 mod 详情
- 删除全局依赖图接口，新增单 mod 子图接口

## 后端（app/bridge.py）

### 新增 `get_mod_dependency_graph(file_path)`

```python
@Slot(str, result=dict)
def get_mod_dependency_graph(self, file_path: str) -> dict
```

- BFS：以 `file_path` 对应 mod 的 `(creator, package)` 为根，递归展开依赖
- 每个依赖：
  - 命中候选 → `pick_highest_version` 取最高版本 → 已安装节点（含 `file_path`）
    - 版本满足 `version_spec` → 边 `satisfied`；否则边 `mismatch`（节点仍是已安装）
  - 未命中 → 缺失虚节点 `is_missing=true` + 边 `missing`
- `visited` 去重防环
- 返回 `{"nodes": [...], "edges": [...]}`
  - 节点：`{name, file_path?, is_missing}`
  - 边：`{source, target, status}`

### 删除

- `get_analysis`、`get_dependency_graph` 两个 slot
- `_analysis_cache` **保留**（`_mod_status` / `get_mod_detail` 仍用 `_analysis()`）

## 前端

### web/app.js

- 移除 data：`analysis`、`graphData`
- 移除方法：`loadGraph`、`renderGraph`
- `loadInitial` / `onScanFinished`：去掉 `loadGraph()` 调用
- `switchView`：去掉 `graph` 分支
- `views` 数组移除 `graph` tab
- `openDetail`：加载详情后调 `get_mod_dependency_graph(file_path)` → `$nextTick` 渲染子图到 `ref="depGraphEl"`
- 渲染样式沿用现有 force graph 配色：缺失节点/边红色虚线、版本不符黄色、正常灰蓝、已安装主色蓝
- 节点点击：`chart.on("click")` → 若 `params.data.file_path` → `closeDetail()` + `openDetail(file_path)`

### web/index.html

- 删除 graph `<section>`（`graph-head` 含"重新加载"按钮、`ref="graphEl"`）
- 详情「依赖」区块：`<ul class="dep-list">` → `<div ref="depGraphEl" class="dep-graph">`，保留「无依赖」空态

### web/style.css

- 新增 `.dep-graph { width: 100%; height: 320px; }`

## 测试（tests/test_bridge.py）

新增 `get_mod_dependency_graph`：
- 直接依赖子图节点/边齐全
- 递归依赖（A→B→C）全部可达
- 缺失依赖生成 `is_missing` 节点 + `missing` 边
- 环形依赖去重防死循环
- 多版本取最高版本 file_path
- 根节点为主 MOD；结构含 nodes/edges

删除：`test_get_analysis_missing_top`、`test_get_dependency_graph`。

## 验证

- `python -X utf8 -m pytest -q`
- `node --check web/app.js`；`pyside6-rcc resources.qrc -o resources_rc.py`
- 冒烟：真实详情打开 → 子图渲染 → 点击依赖节点跳转