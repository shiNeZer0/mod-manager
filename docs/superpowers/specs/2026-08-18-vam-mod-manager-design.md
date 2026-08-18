# VAM Mod 管理器 设计文档

> 日期：2026-08-18

## 目标

构建一个 VAM (Virt-A-Mate) mod 管理器桌面应用，扫描本地收藏目录中的 `.var` 包，提供浏览搜索、依赖分析、重复检测、包内容详情、外部预览图关联等功能。仅管理收藏目录，不涉及 VAM 安装目录。

## 核心概念

- `.var` 文件是标准 ZIP 压缩包，根目录含 `meta.json`，存有创作者、包名、版本、依赖关系等信息
- 文件名遵循 `creator.package.version.var` 约定（如 `xiaotumo.CaoYing.2.var`）
- 收藏目录下常有与 var 同名的 `.jpg/.jpeg/.png` 预览图
- 部分 var 包内嵌预览图（如 `Saves/scene/*.jpg`）

## 技术栈

- Python + PySide6 桌面壳
- QWebEngineView 内嵌 Web UI（Vue3 + ECharts + qwebchannel.js）
- QWebChannel 作为 Python 后端与 JS 前端的桥接
- SQLite 缓存元数据，增量扫描
- PyInstaller 打包单文件分发

## 架构

方案 A：桌面壳 + QWebChannel 桥接。

```
PySide6 窗口
  ├─ QWebEngineView（Vue3 前端：卡片列表/详情/依赖图/重复检测/统计）
  │     ▲ QWebChannel（api + 信号）
  ├─ BridgeService（QObject，向 JS 暴露的 API 层）
  │     ├─ 扫描引擎 scanner.py
  │     ├─ 依赖分析 analyzer.py
  │     ├─ 预览图提取 preview.py
  │     └─ SQLite 缓存 db.py
```

## 模块划分

```
mod-manager/
├── main.py                     # 入口：单实例锁、QApplication、主窗口
├── resources.qrc               # 前端静态资源（编译成 resources_rc.py）
├── app/
│   ├── models.py               # dataclass 数据模型
│   ├── config.py               # 配置管理（目录可手动指定）
│   ├── scanner.py              # 扫描引擎
│   ├── db.py                   # SQLite 缓存层
│   ├── analyzer.py             # 依赖分析 + 重复检测
│   ├── preview.py              # 预览图提取
│   └── bridge.py               # BridgeService(QObject)
├── web/                        # 前端源码
└── tests/                      # pytest 测试
```

## 数据模型

```python
@dataclass
class ModInfo:
    file_path: str              # 绝对路径
    file_name: str              # xiaotumo.CaoYing.2.var
    size_bytes: int
    mtime: float                # 修改时间（增量扫描指纹）
    creator: str
    package: str
    version: str | None
    version_from_name: str      # 从文件名推断版本
    license_type: str | None
    description: str | None
    deps: list[Dependency]
    content_list: list[str]
    vam_version: str | None     # programVersion
    has_meta: bool
    parse_ok: bool
    error: str | None
    internal_preview: str | None  # 包内预览图路径
    external_preview: str | None  # 外部同名图路径
    hash_md5: str

@dataclass
class Dependency:
    key: str                    # "AshAuryn.Pose_Tools.latest"
    author: str
    package: str
    version_spec: str           # "latest" 或具体版本
    license: str | None
    nested: list[Dependency]
```

## SQLite 缓存

- `mods` 表：以 `(source_dir, file_path)` 为唯一键，存全部字段
- `dependencies` 表：外键关联 mod_id，扁平化依赖行
- `scan_state` 表：记录上次扫描目录与时间
- 增量扫描指纹：`(size, mtime)`，未变化则复用缓存行
- 用户数据放 `%LOCALAPPDATA%\ModManager\`（config.json、缓存 SQLite、previews 缓存）

## 目录可手动指定

- 顶部工具栏"选择目录"按钮（QFileDialog），路径持久化到 config.json
- 默认首次启动指向 `G:\Download\xiaotumo_Collection`
- 可切换多个收藏目录，缓存按目录隔离

## 扫描流程

1. 枚举目录内 `*.var`（含子目录）
2. 计算 `(size, mtime)` 指纹，比对缓存：命中复用，否则打开 zip 只读 meta.json 解析
3. 缓存失效清理（磁盘已删文件标记缺失）
4. 全程发进度信号 `scanProgress(cur, total, msg)`

## 依赖分析

- 依赖匹配：`author.package.version_spec`，`latest` 匹配任意版本取最高；指定版本不匹配标 `VERSION_MISMATCH`；找不到标 `MISSING`
- 反向依赖统计：每包被引次数
- 循环检测：DFS 找环
- 按作者聚合统计

## 重复检测

- 同名 `(creator, package)` 多版本 → 版本组
- `hash_md5` 完全相同 → 强重复

## 预览图提取

- 外部：同目录同名 `*.jpg/*.jpeg/*.png`
- 内部：优先 `Saves/scene/*.{jpg,jpeg,png}`，base64 返回，缓存到 `cache/previews/`

## 前端 UI

- 顶部工具栏：重新扫描、进度条、选择目录
- 左侧栏：搜索框、筛选（作者/许可证/状态）、排序
- 主内容区：卡片网格（预览图+作者/包名/版本/大小，异常角标）、视图切换（列表/依赖图/重复检测/统计）
- 详情抽屉：meta.json 渲染、包内文件树、依赖列表（可跳转）、预览图
- 依赖图：ECharts 力导向，红虚线=缺失依赖

## BridgeService API

```python
scan()                          # 触发增量扫描
get_mods(query, filters, sort)  # 列表查询
get_mod_detail(file_path)       # 详情 + 文件树 + 依赖展开
get_preview(file_path)          # base64 预览图
get_analysis()                  # 依赖分析结果
get_duplicates()                # 重复检测结果
get_stats()                     # 按作者/许可证统计

# 信号
scanProgress(cur, total, msg)
scanFinished()
```

## 打包

- `pyrcc resources.qrc -o resources_rc.py` 嵌入前端
- PyInstaller：`--collect-all PySide6` 处理 QWebEngine
- 用户数据放 `%LOCALAPPDATA%\ModManager\`，不写 exe 旁
- 单实例锁 + 全局异常捕获（crash log）

## 容错

损坏的 zip / 无 meta.json / 解析失败 → `parse_ok=False` + 记录 error，不中断扫描，前端"异常"状态展示。

## 测试计划

- pytest 单测：meta.json 解析、依赖匹配/循环/重复、扫描缓存增量
- 集成冒烟：真实 `G:\Download\xiaotumo_Collection` 目录

## 实施阶段

1. **阶段 1**：项目骨架 + 扫描引擎 + SQLite 缓存
2. **阶段 2**：依赖分析与重复检测 + 预览图提取
3. **阶段 3**：PySide6 壳 + BridgeService 桥接层
4. **阶段 4**：前端 Web UI（内嵌 WebEngine）
5. **阶段 5**：打包分发

每阶段完成后确认再进入下一阶段。