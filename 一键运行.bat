@echo off
chcp 65001 >nul
title QZone Export

echo.
echo    ╔══════════════════════════════════╗
echo    ║     🔥 QZone Export            ║
echo    ║  QQ空间内容 → 博客文章          ║
echo    ╚══════════════════════════════════╝
echo.

cd /d "%~dp0"

:: 检查 Python
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [错误] 未找到 Python，请先安装 Python 3.8+
    pause
    exit /b 1
)

:: 安装依赖
echo [1/3] 检查依赖...
pip install -r requirements.txt -q

:: 运行
echo [2/3] 开始抓取...
python qzone_export.py

:: 完成
echo.
echo [3/3] 完毕！输出在 qzone_output\ 文件夹
echo.
echo 导入博客:
echo   posts\*.md   → 博客 src/content/posts/
echo   images\*     → 博客 src/content/posts/images/
echo.

pause
