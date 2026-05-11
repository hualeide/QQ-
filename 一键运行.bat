@echo off
chcp 65001 >nul
title QZone Export
cd /d "%~dp0"

echo.
echo    ╔══════════════════════════════════╗
echo    ║     🔥 QZone Export            ║
echo    ║  QQ空间内容 → 博客文章          ║
echo    ╚══════════════════════════════════╝
echo.

:: 检查 Python
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [错误] 未找到 Python，请先安装 Python 3.8+
    echo        https://www.python.org/downloads/
    pause
    exit /b 1
)

echo [1/3] 检查依赖...
pip install -r requirements.txt -q

echo [2/3] 开始抓取...
python qzone_export.py

echo.
echo [3/3] 完毕！输出在 qzone_output\ 文件夹
echo.
echo 导入博客:
echo   posts\*.md   → 博客 src\content\posts\
echo   images\*     → 博客 src\content\posts\images\
echo.
echo 或直接用: python qzone_export.py --blog=../Firefly-master
echo.
pause
