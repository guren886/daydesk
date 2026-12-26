@echo off
chcp 65001 >nul
cd /d %~dp0
echo DayDesk 打包 exe
echo 需要先安装 PyInstaller：py -m pip install pyinstaller
echo.
py -m PyInstaller --noconfirm --clean --onefile --windowed --name DayDesk --icon assets\icon.ico daydesk.py
if errorlevel 1 (
  echo.
  echo 打包失败。先确认已经安装 PyInstaller，并关闭正在运行的 DayDesk。
  pause
  exit /b 1
)
echo.
echo 打包完成：dist\DayDesk.exe
echo 注意：data.json 会生成在 exe 同目录，发布时不要把自己的 data.json 一起发出去。
pause
