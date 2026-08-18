# 可折叠筛选面板 + 作者/兼容VAM 筛选 设计文档

日期：2026-08-18
状态：已批准（含一次修订：弹出面板位置由底部改为顶部）

## 需求概述

- 筛选框改为可折叠，默认为折叠状态，点击展开
- 吸附按钮常驻 mod 列表下方固定位置，不随滚动
- 筛选条件在原有「搜索 / 状态 / 排序」基础上新增「作者（单选）」与「兼容版本（单选）」
- 作者与兼容版本选项从 mod 表中读取；默认均为「全部」

## 交互与布局

弹出面板位置为**顶部**（用户修订：原设计为底部弹出）。
后经用户再次修订：筛选条件固定到底部，使用**浮动布局**，条件面板与筛选条件整合为同一容器。最终布局：

```
折叠态（单行摘要）：
┌────── 卡片网格（滚动）──────────────────────────┐
│                                                │
└────────────────────────────────────────────────┘
┌───────────────────────────────────────────────┐ ← fixed bottom 全宽浮层
│  ▸ 筛选：作者=xiaotumo · 兼容VAM=1.2   共16个   │
└───────────────────────────────────────────────┘

展开态（容器变高，表单向上溢出）：
┌───────────────────────────────────────────────┐ ← fixed bottom
│  [搜索 作者/包名____] [状态▾] [排序▾]          │
│  [作者▾] [兼容VAM▾]     [重置]      [收起▾]     │
│ 摘要行：筛选：作者=x · 兼容VAM=1.2 共16个 ▸     │
└───────────────────────────────────────────────┘
```

### 状态

| 项 | 值 |
|---|---|
| 默认折叠态 | 是（容器只显示单行摘要） |
| 容器定位 | `position: fixed` 贴视口底部、全宽浮层，与滚动无关 |
| 展开交互 | 点击摘要行 → 同一容器内挤出表单区（搜索/状态/排序/作者/兼容VAM/重置/收起） |
| 折叠交互 | 点「收起」或再次点击摘要行折回 |
| 列表防遮挡 | `.view` 底部留白 `padding-bottom: 84px` |
| 作者 & 兼容VAM | 下拉单选；默认「全部」；另有「未知」哨兵选项 |

### 吸底按钮文案

- 无条件时：`筛选条件 ▾` + `共 N 个`
- 有条件时：`筛选：作者=xxx · 兼容VAM=yyy ▾` + `共 N 个`

## 后端

### `get_mods` 签名扩展

```
@Slot(str, str, str, str, str, result=list)
def get_mods(query, status_filter, sort_key, author="", vam_version="")
```

- `author` / `vam_version`：精确匹配 `m.creator` / `m.vam_version`；
  值为哨兵 `__unknown__` 时匹配「字段为空（None 或 ""）」；
  空字符串表示不过滤（全部）。
- 与 query、status_filter 为 AND 关系；保持现有排序逻辑。
- 默认参数保证向后兼容前端与测试（显式传递亦可）。

### 新增 `get_filter_options`

```
@Slot(result=dict)
def get_filter_options(self) -> dict
```

- 遍历 `self._db.iter_all_mods()`（跨 source_dir 全量）。
- `authors`：非空的 `m.creator` 去重排序。
- `vam_versions`：非空的 `m.vam_version` 去重排序。
- 空值不入列表（由前端「未知」选项覆盖）。
- 返回 `{"authors": [...], "vam_versions": [...]}`。
- 缓存 `_filter_options_cache`；在 `scan()` / `scan_sync()` / `cleanup_cache()`
  中失效（与 `_analysis_cache` 同生命周期管理）。

## 前端

- `web/index.html`：单个 `.filter-dock` 底部浮动容器 = 摘要行（`.filter-fab`）+ `v-if="panelOpen"` 表单区（`.filter-fields`，transition 包裹）。
- `web/style.css`：`.filter-dock`（`position: fixed; bottom/left/right: 0` 全宽浮层）、`.filter-fields` 表单区、`filter-dock` 展开/收起过渡、`.view` 底部留白 84px。
- `web/app.js`：无布局逻辑改动（`panelOpen`/`togglePanel`/`filterSummary` 沿用）。

| 数据 | 说明 |
|---|---|
| `panelOpen: false` | 表单区展开/收起 |
| `authorFilter: ""` | 当前作者筛选（`__unknown__` 表示未知） |
| `vamFilter: ""` | 当前兼容VAM筛选 |
| `authorOptions: []` | 作者下拉选项 |
| `vamOptions: []` | 兼容VAM下拉选项 |

- `loadMods()` 传入 5 参；`loadFilterOptions()` 初始化与扫描完成时调用。
- 按钮摘要计算：非空筛选条件拼接；无条件显示「筛选条件」。
- 重置按钮：清空 `query`、`statusFilter=all`、`sortKey=name`、
  `authorFilter=""`、`vamFilter=""` 并 `loadMods()`。

## 测试

`tests/test_bridge.py` 新增：
- `get_filter_options` 返回去重作者/版本；未知 mod 的空值不列入选项
- `get_mods` 按作者精确过滤、按 `__unknown__` 作者过滤
- `get_mods` 按 vam_version 精确过滤、按 `__unknown__` 过滤
- 作者与兼容VAM AND 组合
- 缓存失效：`scan_sync()` 后 `get_filter_options` 反映新增 mod

校验：`python -m pytest -q`；前端 `node --check web/app.js`；
重编译 `resources_rc.py`；冒烟验证 fixed 贴底、单容器展开、摘要与重置
（`tests/smoke_dock_filter.py`）。