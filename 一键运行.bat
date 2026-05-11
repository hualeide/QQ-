@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo.
echo ═══════════════════════════════════════════
echo   🔥 QZone Export - QQ空间内容导出
echo ═══════════════════════════════════════════
echo.

:: 检查 Python
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [错误] 未找到 Python，请先安装 Python 3.8+
    echo        下载地址: https://www.python.org/downloads/
    pause
    exit /b 1
)

:: 安装依赖
echo [1/3] 检查依赖...
pip install -r requirements.txt -q

:: 运行
echo [2/3] 启动...
echo.
python main.py %*

echo.
echo [3/3] 完成！
echo 输出目录: qzone_output\
pause
