# VAM Mod 管理器

本地版 Virt-A-Mate 收藏目录管理器：扫描 `.var` 包并展示元数据、依赖关系、重复包与统计信息。桌面应用（PySide6 + 内嵌 Web UI）。

## 功能特性

- **扫描收藏目录**：增量扫描，首次全量、二次起增量（按文件指纹跳过未变更的包），进度实时显示
- **浏览与搜索**：卡片网格展示包名/作者/版本/大小/预览图，支持按关键词、状态筛选、排序
- **依赖分析**：每个包的依赖匹配（已满足 / 缺失 / 版本不符）、反向依赖、缺失依赖 Top 统计
- **依赖图**：ECharts 力导向图，缺失依赖以红色虚节点与红色虚线标出，可拖拽/缩放
- **重复检测**：同 (作者, 包名) 多版本归组，md5 完全相同的文件标记为强重复
- **详情抽屉**：meta.json 完整字段、依赖列表（可跳转）、包内文件树、预览图
- **统计**：作者分布（柱状图）、许可证分布与内容类型分布（饼图）
- **容错**：损坏或无 meta.json 的包标记为"解析失败"，不中断扫描

## 运行说明

### 使用打包好的可执行文件

```bat
dist\ModManager.exe
```

- 首次启动自动扫描默认收藏目录（`G:\Download\xiaotumo_Collection`），可在界面右上角"选择目录"重新指定
- 单实例：重复启动会直接退出
- 用户数据保存在 `%LOCALAPPDATA%\ModManager\`（config.json、SQLite 缓存、预览图、crash log），不写入程序目录

### 从源码运行

```bat
python -m pip install -r requirements.txt
python -m pytest          # 运行测试
python main.py            # 启动应用
```

> 无头环境测试需设置 `QT_QPA_PLATFORM=offscreen`。

## 构建发布版

```bat
python -m pip install -r requirements.txt
pyside6-rcc resources.qrc -o resources_rc.py   # 前端静态资源内嵌（web/* → qrc）
pyinstaller mod-manager.spec --noconfirm        # 产物: dist\ModManager.exe
```

> 单文件约 240 MB（包含完整 Qt + QWebEngine 运行时）。

## 项目结构

```
app/
  config.py     # 配置持久化（%LOCALAPPDATA%\ModManager\config.json）
  models.py     # ModInfo / Dependency 数据模型
  parser.py     # meta.json 解析（只读 zip 中央目录，不解压整包）
  db.py         # SQLite 增量缓存
  scanner.py    # 扫描引擎（文件指纹增量 + 进度回调）
  analyzer.py   # 依赖匹配 / 循环检测 / 重复检测（纯函数）
  preview.py    # 预览图提取（外部同名图 + 包内内嵌图，base64 返回）
  bridge.py     # QWebChannel 桥接层（BridgeService，后台线程扫描）
web/
  index.html    # 前端页面骨架
  app.js        # Vue 应用逻辑（列表/详情/图/统计）
  style.css     # 前端样式
  lib/          # 离线前端库（Vue3 / ECharts / qwebchannel.js）
main.py         # 入口：单实例锁、全局异常捕获、主窗口
resources.qrc   # 前端静态资源打包清单
mod-manager.spec # PyInstaller 打包配置
```

## 常见问题

- **界面空白 / 图表不显示**：QWebEngine 依赖系统 GPU，若在虚拟机或远程桌面环境异常，请更新显卡驱动或换用真实桌面运行。
- **启动后立即退出**：请查看 `%LOCALAPPDATA%\ModManager\logs\crash_*.log`。
- **重复启动无反应**：单实例锁生效，属正常行为。

## 技术栈

Python 3.11+ · PySide6（QWebEngineView + QWebChannel）· Vue3 · ECharts · SQLite · PyInstaller
