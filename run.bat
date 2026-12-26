@echo off
chcp 65001 >nul
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py "%~dp0daydesk.py" gui
) else (
  where python >nul 2>nul
  if %errorlevel%==0 (
    python "%~dp0daydesk.py" gui
  ) else (
    echo 没找到 Python，请先安装 Python，并勾选 Add python.exe to PATH。
    echo 下载地址：https://www.python.org/downloads/
    pause
  )
)
