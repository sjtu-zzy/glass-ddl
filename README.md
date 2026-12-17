# GlassDDL

一个轻量、Apple 风格的半透明毛玻璃桌面悬浮日程 & DDL 小组件，配有同步联动的 Python 命令行工具（CLI）。

![GlassDDL Preview](docs/preview.png)

## 特性

- **Apple 风格毛玻璃卡片**：无边框圆角悬浮卡片、柔和阴影、浅色 / 深色（Frosted Light / Dark）一键切换、三档透明度循环（`96%` / `86%` / `74%`）。
- **直观的日程 & DDL 管理**：
  - 圆形彩色复选框（红/橙/蓝/紫/绿 5 种标签），点击即标记完成或恢复。
  - 自动按截止时间排序，实时计算语义化倒计时胶囊（已逾期 / 24h 内紧急 / 72h 内临近 / 常规 / 无截止）。
  - 内联添加与编辑面板（双击任务即可编辑），支持 `今天`、`明天`、`+3天`、`无截止` 快捷预设及日历时间选择器。
  - 单击右上角 `−` 可折叠成单行「下一项 DDL」迷你胶囊，不占桌面空间。
- **Windows 桌面贴附 & 友好交互**：
  - **默认仅悬浮在桌面层（`桌` 模式）**：挂靠在 Windows 桌面层之后，不遮挡工作窗口、不进入任务栏 / `Alt+Tab`，且按 `Win+D` 显示桌面时依然稳稳留在桌面上；需要时也可点击顶部 `桌`/`顶` 按钮临时切换顶层置顶。
  - **开机自动启动 & 单实例防重复**：支持通过托盘菜单「开机自动启动」或 CLI (`glass-ddl autostart on`) 写入 `HKCU\...\Run`，再次启动自动唤醒已有窗口。
  - **系统托盘常驻 & 快捷键**：点击关闭按钮自动收起到托盘，右键菜单快速显示/添加/自启/退出；支持 `Ctrl+N` 新建、`Esc` 关闭输入面板、`Enter` 提交。
- **CLI 与桌面组件实时联动**：命令行增删改任务后，桌面悬浮窗通过文件监听自动刷新，无需重启。

## 快速开始

### 方式 A：直接下载 Windows 独立 `.exe`（推荐）

前往 [GitHub Releases](https://github.com/sjtu-zzy/glass-ddl/releases) 下载 `GlassDDL.exe`，双击即可作为桌面小组件运行；右键系统托盘图标可一键勾选 **「开机自动启动」**。

如需本地自行打包 `.exe`：

```bash
pip install pyinstaller -r requirements.txt
python scripts/build_exe.py
# 输出位于 dist/GlassDDL.exe
```

### 方式 B：从源码运行 / 安装 CLI

要求 Python >= 3.10：

```bash
git clone https://github.com/sjtu-zzy/glass-ddl.git
cd glass-ddl
pip install -e .
```

或者仅安装依赖后直接以模块方式运行：

```bash
pip install -r requirements.txt
python -m glass_ddl
```

### 2. 启动桌面悬浮小组件

```bash
glass-ddl
# 或
python -m glass_ddl ui
```

## 命令行（CLI）用法

通过命令行快速管理日程，桌面小组件会实时同步更新：

```bash
# 添加一条带截止时间的 DDL（支持具体日期、MM-DD、+2h/+3d、今天/明天）
glass-ddl add "提交算法实验报告" -d "2026-12-20 20:00" -t red -n "PDF 终稿"
glass-ddl add "组会汇报" -d "明天 15:00" -t orange
glass-ddl add "回复邮件" -d "+2h" -t blue
glass-ddl add "整理书单"

# 查看任务列表（默认只看待办）
glass-ddl list
glass-ddl list --all
glass-ddl list --done

# 标记完成 / 取消完成 / 删除（支持 ID 前缀匹配）
glass-ddl done a1b2
glass-ddl undone a1b2
glass-ddl rm a1b2

# 清理所有已完成任务
glass-ddl clear-done

# 管理 Windows 开机自动启动
glass-ddl autostart on
glass-ddl autostart status
glass-ddl autostart off
```

> 数据与窗口配置默认保存在 `~/.glass_ddl/`（`tasks.json` 与 `config.json`），可通过环境变量 `GLASS_DDL_HOME` 自定义存储目录。

## 项目结构

```text
glass-ddl/
├── glass_ddl/
│   ├── __init__.py
│   ├── __main__.py        # python -m glass_ddl 入口
│   ├── cli.py             # 命令行子命令实现
│   ├── launcher.py        # PyInstaller EXE 打包入口
│   ├── models.py          # Task 数据结构、时间解析、倒计时与排序
│   ├── storage.py         # 原子化 JSON 读写与配置管理
│   ├── win_desktop.py     # Windows 桌面层适配与开机自启注册表
│   └── ui/
│       ├── main_window.py # 无边框悬浮主窗体、托盘与文件监听
│       ├── theme.py       # Apple 浅色/深色主题与 QSS 样式表
│       └── widgets.py     # AppleCheckBox、任务行卡片、内联编辑面板
├── scripts/
│   ├── build_exe.py       # 一键打包 dist/GlassDDL.exe
│   ├── capture_preview.py # 渲染生成 Light/Dark 预览图
│   └── make_icon.py       # 生成多尺寸 Windows 应用图标
├── tests/
│   └── test_core.py       # 核心逻辑与 CLI 单元测试
├── pyproject.toml
├── requirements.txt
└── LICENSE
```

## 运行测试

```bash
python -m unittest discover -s tests -v
```

## License

[MIT](LICENSE)
