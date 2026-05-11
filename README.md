<div align="center">

# 🔥 QZone Export

**一键抓取 QQ 空间 → 博客 Markdown**

[![Python](https://img.shields.io/badge/Python-3.8+-blue)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT-green)](LICENSE)
[![Release](https://img.shields.io/badge/Download-Release-brightgreen)](../../releases)

*把那些年发过的矫情说说，变成你博客里最真实的日记。*

</div>

---

## 🎯 它能做什么

- 🗣️ **说说** — 正文 + 图片 + 评论，一条不落
- 📝 **日志** — 正文 + 图片 + 分类，全文导出
- 🖼️ **图片** — 自动下载到本地，路径自动修复
- 🔐 **零配置登录** — 自动读取 Chrome / Edge / Firefox 的 Cookie
- 📦 **博客就绪** — 生成 Firefly / Fuwari 兼容的 Frontmatter
- 🖥️ **封面图** — 自动设置 `image:`，博客卡片直接展示

## ⚡ 小白模式

| 平台 | 操作 |
|------|------|
| 🪟 Windows | [下载 Release](../../releases) → 解压 → 双击 `QZone导出.exe` |
| 🍎 Mac | 双击 `一键运行.command` |
| 🐧 Linux | `./一键运行.sh` |

> **Windows 用户无需安装 Python**，exe 自带运行环境。

## 🔧 命令行模式

```bash
pip install -r requirements.txt

# 基础用法
python qzone_export.py                    # 自动读 Cookie，交互输入 QQ 号
python qzone_export.py 1234567890         # 指定 QQ 号

# 🎯 一步到位：直接输出到 Firefly 博客
python qzone_export.py --blog ../Firefly-master
```

## 📁 输出结构

```
qzone_output/
├── posts/                    # Markdown 文章
│   ├── 20260501-ss-abc.md   # 说说
│   └── 20250601-blog-xyz.md # 日志
└── images/                   # 配图（webp 优化）
```

## 📥 导入博客

```bash
cp qzone_output/posts/*.md  你的博客/src/content/posts/
cp qzone_output/images/*    你的博客/src/content/posts/images/
```

或直接用 `--blog` 参数跳过手动复制。

## 🔐 Cookie 怎么来

程序按优先级自动尝试：

1. 同目录的 `qzone_cookie.txt`（手动粘贴）
2. Chrome 浏览器自动读取
3. Edge 浏览器自动读取
4. Firefox 浏览器自动读取

都没读到？运行 `python qzone_export.py login` 看指引，30 秒搞定。

## ⚠️ 常见问题

| 现象 | 原因 | 解决 |
|------|------|------|
| `-3000` | Cookie 过期 | 重新登录 QQ 空间 |
| `-10000` / `501` | 频率限制 | 等几分钟自动重试 |
| 日志抓失败 | QQ 日志 API 已废弃 | 目前仅支持说说 |

## 📄 License

MIT — 随便用，随便改。
