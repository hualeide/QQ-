# 🔥 QZone Export

一键抓取 QQ 空间说说 + 日志 + 图片 + 评论，生成 **[Firefly](https://github.com/CuteLeaf/Firefly)** / **[Fuwari](https://github.com/saicaca/fuwari)** 博客兼容的 Markdown 文章。

> 把那些年发过的矫情说说，变成你博客里最真实的日记。

## ✨ 功能

- 🗣️ **说说** —— 含正文、图片、评论
- 📝 **日志** —— 含正文、图片、分类
- 🖼️ **图片** —— 自动下载到本地，修复路径
- 🔐 **自动登录** —— 无需手动获取 Cookie，自动读 Chrome / Edge / Firefox
- 📦 **博客适配** —— 生成的 Markdown 直接可导入 Firefly/Fuwari

## 🚀 快速开始

| 平台 | 一键运行 |
|------|---------|
| 🪟 Windows | 双击 `一键运行.bat` |
| 🍎 Mac | 双击 `一键运行.command` |
| 🐧 Linux | `chmod +x 一键运行.sh && ./一键运行.sh` |

或命令行：

```bash
pip install -r requirements.txt
python qzone_export.py
# 或指定 QQ 号
python qzone_export.py 1234567890
# 或直接输出到 Firefly 博客
python qzone_export.py --blog ../Firefly-master
# 或组合使用
python qzone_export.py 1234567890 --blog ../Firefly-master
```

程序会自动从浏览器读取 Cookie，抓取全部内容，输出到 `qzone_output/`:

```
qzone_output/
├── posts/          # Markdown 文章
│   ├── 20260501-ss-abc123.md
│   └── 20250601-blog-xyz789.md
└── images/         # 配图
    └── xxxxxx.jpg
```

## 📥 导入博客

以 Firefly 为例：

```bash
# 复制文章
cp qzone_output/posts/*.md  your-blog/src/content/posts/

# 复制图片
cp qzone_output/images/*    your-blog/src/content/posts/images/
```

然后 `npm run build` 即可。

## 🔧 手动 Cookie

如果自动读取失败，可以手动获取：

1. 浏览器打开 https://user.qzone.qq.com/ 并登录
2. `F12` → `Application` → `Cookies` → 全选复制
3. 粘贴到本目录的 `qzone_cookie.txt`
4. 再次运行

或直接运行 `python qzone_export.py login` 查看指引。

## 📋 生成的文章格式

```markdown
---
title: "第一条说说内容"
published: 2025-04-06
description: "第一条说说内容的描述..."
image: ./images/xxxxxx.jpg
tags: [shuoshuo]
category: 说说
draft: false
---
> 2025-04-06 17:24

说说正文内容...

![](./images/xxxxxx.jpg)

**Comments:**
- **朋友昵称**: 评论内容

---
*from QZone*
```

## 🛡️ 限流说明

QQ 空间 API 有频率限制。程序内置了重试和等待机制。如果遇到 `-10000` 或 `501` 错误，会自动等待后重试，一般几分钟内可恢复。

## 📄 License

MIT
