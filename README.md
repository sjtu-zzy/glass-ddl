# GlassDDL

一个轻量、Apple 风格的半透明毛玻璃桌面悬浮日程 & DDL 小组件，配有同步联动的 Python 命令行工具（CLI）。

![GlassDDL Preview](docs/preview.png)

## 特性

- **Apple 风格毛玻璃卡片**：无边框圆角悬浮卡片、柔和阴影、浅色 / 深色（Frosted Light / Dark）一键切换、三档透明度循环（`96%` / `86%` / `74%`）。
- **直观的日程 & DDL 管理**：
  - 圆形彩色复选框（红/橙/蓝/紫/绿 5 种标签），点击即标记完成或恢复。
  - 自动按截止时间排序，实时计算语义化倒计时胶囊（已逾期 / 24h 内紧急 / 72h 内临近 / 常规 / 无截止）。
  - 内联添加与编辑面板（双击任务即可编辑），支持 `今天`、`明天`、`+3天`、`无截止` 快捷预设及日历时间选择器。
  - 单击右上角 `−` 可折叠成单行「下一项 DDL」迷你胶囊（含下节课 + 下个 DDL），不占桌面空间。
- **课程表导入与今日课表视图（NEW）**：
  - 一键导入 `.ics`（WakeUp / 教务日历）、`.csv`、`.json` 课表文件（也支持内置导出 CSV/ICS 示例模板与手动增删课程）。
  - 顶部新增「课表」标签页，采用 Apple Calendar 风格彩色竖条卡片展示当天课程，自动标注 `上课中 · 剩 Xm` / `Xm 后上课` / `已下课`，支持按天切换与学期周次（单双周）自动过滤。
- **周期性日程（NEW）**：
  - 创建或编辑任务时可设为 `每天` / `工作日` / `每周` / `每月` 重复，勾选完成当前期后**自动生成下一期日程**（月末自动对齐、工作日跳过周末）。
- **DDL & 上课智能桌面提醒（NEW）**：
  - 后台定时检查即将截止的任务（支持全局默认提前时间及单任务自定义提前 15m/30m/1h/关闭）与即将开始的课程，通过系统托盘气泡 + 轻提示音 + 卡片内 Toast 通知提醒，不重复打扰。
- **灵动岛番茄专注计时器（NEW）**：
  - 点击顶部 `◎` 或任意任务行 `▶` 按钮即可展开 Apple Dynamic Island 风格的专注倒计时胶囊，完成专注后自动累计任务番茄数 `🍅×N`。
- **高效检索与偏好设置（NEW）**：
  - `Ctrl+F` 快捷搜索 + 5 色标签过滤，支持一键导出/恢复全量 JSON 数据备份与右下角拖拽调整窗口大小。
- **v0.4.0 惊喜升级**：
  - **Apple 圆环进度条**：顶部实时展示完成圆环、逾期数、今日课程数与累计番茄专注数。
  - **任务标星、子任务与右键快捷菜单**：`★` 标星置顶、内联子任务勾选清单，右键一键延后 2 小时 / 延后 1 天 / 专注。
  - **macOS 风格悬浮提醒横幅**：不受 Windows 勿扰模式屏蔽，自带「延后 10 分」按钮；支持 `Ctrl+K` 自然语言速记与可视化**周课表视图**。
- **Windows 桌面贴附 & 友好交互**：
  - **默认仅悬浮在桌面层（`桌` 模式）**：挂靠在 Windows 桌面层之后，不遮挡工作窗口、不进入任务栏 / `Alt+Tab`，且按 `Win+D` 显示桌面时依然稳稳留在桌面上；需要时也可点击顶部 `桌`/`顶` 按钮临时切换顶层置顶。
  - **开机自动启动 & 单实例防重复**：支持通过托盘菜单「开机自动启动」或 CLI (`glass-ddl autostart on`) 写入 `HKCU\...\Run`，再次启动自动唤醒已有窗口。
  - **系统托盘常驻 & 快捷键**：点击关闭按钮自动收起到托盘，右键菜单快速显示/添加/自启/退出；支持 `Ctrl+N` 新建、`Ctrl+K` 智能速记、`Ctrl+F` 搜索、`Esc` 关闭输入/搜索栏、`Enter` 提交。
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

# 自然语言智能速记 / 标星 / 延后
glass-ddl quick "明天 18:00 交实验报告 #red 每周"
glass-ddl star a1b2
glass-ddl snooze a1b2 120

# 添加周期性日程与自定义提醒
glass-ddl add "每日英语听力" -d "今天 21:00" -t purple -r daily --remind 15
glass-ddl add "周报提交" -d "明天 18:00" -t orange -r weekly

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

# 课表管理（导出模板 / 导入课表 / 查看今日课表）
glass-ddl timetable sample timetable.csv
glass-ddl timetable import timetable.csv --replace
glass-ddl timetable today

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
│   ├── models.py          # Task 数据结构、时间解析、周期递推、倒计时与排序
│   ├── reminders.py       # DDL 与上课提醒引擎（含防重复触发）
│   ├── storage.py         # 原子化 JSON 读写与配置管理
│   ├── timetable.py       # .ics/.csv/.json 课表导入器与周次过滤存储
│   ├── win_desktop.py     # Windows 桌面层适配与开机自启注册表
│   └── ui/
│       ├── dialogs.py     # 可视化周课表视图、课表管理与偏好设置对话框
│       ├── main_window.py # 无边框悬浮主窗体、托盘与文件监听
│       ├── notifications.py # macOS 风格桌面悬浮提醒横幅（支持延后）
│       ├── theme.py       # Apple 浅色/深色主题与 QSS 样式表
│       └── widgets.py     # ActivityRing、AppleCheckBox、FocusIsland 与卡片组件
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
