#!/bin/bash
set -e
cd "$(dirname "$0")"

echo ""
echo "═══════════════════════════════════════════"
echo "  🔥 QZone Export - QQ空间内容导出"
echo "═══════════════════════════════════════════"
echo ""

# 检查 Python
if ! command -v python3 &> /dev/null; then
    echo "[错误] 未找到 Python3，请先安装 Python 3.8+"
    exit 1
fi

# 安装依赖
echo "[1/3] 检查依赖..."
pip3 install -r requirements.txt -q

# 运行
echo "[2/3] 启动..."
echo ""
python3 main.py "$@"

echo ""
echo "[3/3] 完成！"
echo "输出目录: qzone_output/"
