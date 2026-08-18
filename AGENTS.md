# AGENTS.md

VAM Mod 管理器：PySide6 桌面应用 + 内嵌 Web UI（Vue3 + ECharts），前后端通过 QWebChannel 桥接。
后端 Python 3.11+（使用 `str | None` 语法）；前端是离线单文件 Vue3 应用，无构建工具链。

## 关键命令

- 全量测试：`python -X utf8 -m pytest -q`（`-X utf8` 避免 Windows GBK 控制台中文乱码）
- 单测：`python -X utf8 -m pytest tests/test_bridge.py`
- **改前端后必须重编译资源**：`pyside6-rcc resources.qrc -o resources_rc.py`
  —— `web/*` 经 qrc 内嵌加载，不读磁盘文件，不重编译则改动不生效
- 前端 JS 语法校验：`node --check web/app.js`（无前端测试框架，仅此）
- 运行：`python main.py`；无头/CI 需 `QT_QPA_PLATFORM=offscreen`
- 打包：`pyinstaller mod-manager.spec --noconfirm` → `dist\ModManager.exe`
  - **注意：所有 `*.spec` 被 `.gitignore` 排除**（含 slim/onedir 变体），只在本地存在，不入库
  - `scripts/gen_slim_lists.py` 生成 slim 变体的 binaries/datas 清单（内含硬编码的 PySide6 路径）

## 测试注意事项

- `tests/conftest.py` autouse fixture 把 `LOCALAPPDATA` 指向临时目录——**所有测试禁止触碰真实用户配置**（`%LOCALAPPDATA%\ModManager\config.json`）。此隔离是硬约束，勿移除（曾有测试污染真实 config 的前科）
- `tests/test_*.py` 是 pytest 用例；`tests/smoke_*.py` 是**手动诊断脚本**（直接 `python` 运行，非测试用例），启动真实 QApplication/QWebEngineView 且默认指向 `G:\Download\xiaotumo_Collection`，需真实显示环境
- 测试构造 mod 用 `tests/test_bridge.py` 的 `_mk_var` / `_mk_var_with_program` helper（写入真实 JPEG 字节，缩略图生成依赖可解码图片）
- 桥接测试中弹窗类需 mock：patch `PySide6.QtWidgets.QFileDialog` / `QMessageBox`（见 `test_export_mod_*`）

## 架构要点

- 前端与 Python 的**唯一接口**是 `app/bridge.py` 的 `BridgeService`（`@Slot` 暴露给 JS）。新增前端功能须在此加 slot
- `web/app.js` 是 IIFE 单文件 Vue 应用；页面经 `qrc:/web/index.html` 加载（`main.py`）
- 扫描跑在 `_ScanWorker` 后台线程；`scanFinished` 信号必须用 **lambda 包装 connect**（`bridge.py` 有注释说明——直接 connect 类方法会导致信号送达不了前端）
- `app/analyzer.py` 是纯函数（依赖匹配/循环/重复检测）；`pick_highest_version` 用于同 (creator, package) 取版本最高
- 筛选支持 `__unknown__` 哨兵值（匹配空 creator / vam_version）
- 依赖分析与筛选选项缓存经 `_invalidate_caches()` 统一失效（扫描/清理/换目录时调用）

## 约定

- 代码注释、文档、commit message 用中文
- 新功能先写设计文档到 `docs/superpowers/specs/YYYY-MM-DD-<topic>-design.md`
- 用户数据/缓存全在 `%LOCALAPPDATA%\ModManager\`（config.json、SQLite、缩略图、crash log），从不写程序目录
