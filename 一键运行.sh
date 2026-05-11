#!/usr/bin/env bash
# 🔥 QZone Export - Linux 一键运行
set -e
cd "$(dirname "$0")"

echo
echo "   ╔══════════════════════════════════╗"
echo "   ║     🔥 QZone Export            ║"
echo "   ║  QQ空间内容 → 博客文章          ║"
echo "   ╚══════════════════════════════════╝"
echo

if ! command -v python3 &>/dev/null; then
    echo "[错误] 未找到 Python3，请先安装: sudo apt install python3"
    exit 1
fi

echo "[1/3] 检查依赖..."
python3 -m pip install -r requirements.txt -q

echo "[2/3] 开始抓取..."
python3 qzone_export.py

echo
echo "[3/3] 完毕！"
echo "  posts/*.md   → 博客 src/content/posts/"
echo "  images/*     → 博客 src/content/posts/images/"
echo
