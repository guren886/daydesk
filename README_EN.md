# DayDesk

A local-first daily desktop helper for Windows. No account, no cloud upload, no automatic file deletion.

## Two editions

| Edition | Best for | How to run |
|---|---|---|
| No-install edition | Most users | Open the `免安装版` folder and double-click `DayDesk-免安装版.bat` |
| Python edition | Developers / packaging an exe | Double-click `run.bat`, or use `build_exe.bat` |

The no-install edition uses built-in Windows PowerShell + WinForms. It needs neither Python nor PyInstaller.

## Language

First launch follows your Windows language: Chinese systems start in Chinese, other systems start in English. You can switch anytime in **Settings & Data → Language**, save, and restart DayDesk.

## Features

- Today overview: PC status, Downloads/Desktop summary, tasks, reminders, focus minutes
- File organizer: scan, duplicates, organize by type/month, batch rename, undo, search, old files, empty folders
- Tasks & focus: priorities, due dates, reminders, notes, focus timer
- Clipboard & text: clipboard history, text cleanup, JSON formatting, link/email/phone extraction, strong passwords
- Maintenance: disk usage, startup items, memory-heavy apps, installed apps, Ping, scheduled shutdown/restart
- Shortcuts & backup: folders/apps/websites, incremental backup, verify, restore
- Settings & data: language, font size, export/import, open data folder

## Privacy

Data stays in a local `data.json` next to the app. DayDesk does not upload data, does not delete files automatically, and does not change system settings on its own. File organizing always previews first and can be undone.

## License

Noncommercial use only. Personal use, modification, and sharing are free; commercial use or selling requires permission. See [LICENSE](LICENSE).
