# DayDesk 今日桌面

给普通 Windows 用户的每日电脑助手：把大多数人每天都会遇到的电脑小事，放到一个窗口里。


## 解决什么问题

- 下载文件夹和桌面越来越乱，不知道什么占空间；
- 找不到重复文件和大文件，批量改名麻烦；
- 待办、提醒、专注计时散落在不同软件里；
- 复制来的文字有空行、重复行，临时生成强密码还要找网站；
- 开机启动项太多、C 盘快满了，却不知道先看哪里；
- 常用文件夹和网址每次都要翻，重要文件忘了备份。

## 功能

| 页签 | 能做什么 |
|---|---|
| 今日概览 | 电脑状态、下载/桌面统计、今日待办、提醒、每日简报 |
| 文件整理 | 扫描、搜索、旧文件、空文件夹、重复文件、按类型/月份整理、批量重命名、撤销 |
| 待办专注 | 待办优先级/截止日期/筛选/编辑、重复提醒、随手记、专注计时 |
| 剪贴板与文本 | 剪贴板记录搜索/置顶、文本清理、链接提取与去跟踪参数、JSON、强密码 |
| 电脑维护 | 磁盘空间、占用内存程序、已安装软件、启动项、网络/Ping、定时关机 |
| 快捷启动与备份 | 常用文件夹/程序/网址一键打开；增量备份、检查和恢复 |
| 设置与数据 | 字体大小、剪贴板隐私、数据导出/导入、快捷键说明 |

## 设计原则

- **不用账号**：打开就能用；
- **数据不出机**：待办、提醒、笔记只保存在本机 `data.json`；
- **不自动删除**：重复文件只列出来，整理和重命名先预览、确认后执行、可撤销；
- **不乱改系统**：启动项只读列表，清理只统计和打开 Windows 官方存储设置；
- **零依赖**：只用 Python 标准库，不需要 `pip install`。

## 两个版本

| 版本 | 适合谁 | 打开方式 |
|---|---|---|
| 免安装版 | 大部分普通用户 | 打开 `免安装版` 文件夹，双击 `DayDesk-免安装版.bat` |
| Python 版 | 想改代码、打包 exe、继续开发的人 | 双击 `run.bat`，或用 `build_exe.bat` 打包 |

免安装版用 Windows 自带 PowerShell + WinForms，不需要 Python，不需要 PyInstaller。两个版本数据文件分开保存。

## Python 版怎么运行

1. 安装 Python，安装时勾选 **Add python.exe to PATH**。
2. 解压项目。
3. 双击 `run.bat`。

完整操作和原理见 `使用说明书.html`。按 `Ctrl+K` 可快速找功能。

打包 exe：在 Windows 上安装 PyInstaller 后双击 `build_exe.bat`。

## 命令行

```bat
py daydesk.py snapshot
py daydesk.py scan D:\Downloads
py daydesk.py duplicates D:\Downloads --recursive
py daydesk.py organize D:\Downloads
py daydesk.py organize D:\Downloads --apply
py daydesk.py rename D:\Photos --prefix 旅行 --date
py daydesk.py backup D:\Documents E:\Backup\Documents
py daydesk.py undo
py daydesk.py report
```

## 当前限制

- 需要安装 Python，还没有打包 exe；
- 提醒只在程序开着时弹窗；
- 剪贴板长期保存默认关闭，可在设置里开启；
- 备份是简单增量复制，不是专业备份软件；
- Windows 界面需要在真实 Windows 电脑上继续测试。

## 许可证

非商业许可：个人可免费使用、修改和分享，**未经许可不得商用或出售**，见 [LICENSE](LICENSE)。
