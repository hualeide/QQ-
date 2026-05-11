# 🔥 QZone Export v2.0

一键抓取 QQ 空间说说 + 日志 + 图片 + 评论，生成 **[Firefly](https://github.com/CuteLeaf/Firefly)** / **[Fuwari](https://github.com/saicaca/fuwari)** 博客兼容的 Markdown 文章。

> 把那些年发过的矫情说说，变成你博客里最真实的日记。

---

## ✨ 功能

- 🗣️ **说说全量导出** — API 总量交叉校验，tid 去重，绝不漏一条
- 📝 **日志导出** — 含正文、图片、分类
- 🖼️ **图片并发下载** — 8线程并行 + 断点续传
- 🔐 **自动登录** — 读 Chrome / Edge / Firefox（多Profile + AES解密）
- 📦 **博客适配** — Firefly/Fuwari 兼容 Front Matter
- 📋 **筛选导出** — 按年份、类型、是否含转发
- ⏳ **断点续传** — `.progress.json` 记录进度，支持 `--resume`
- 🛡️ **智能容错** — 多端点 failover、指数退避+抖动、WAF 自动等待

---

## 🚀 快速开始

| 平台 | 命令 |
|------|------|
| 🪟 Windows | 双击 `一键运行.bat` |
| 🍎 Mac | 双击 `一键运行.command` |
| 🐧 Linux | `chmod +x 一键运行.sh && ./一键运行.sh` |

或手动：

```bash
pip install -r requirements.txt
python main.py
```

---

## 📖 用法

```bash
# 默认：自动读浏览器Cookie，交互输入QQ
python main.py

# 指定QQ号
python main.py 1234567890

# 直接输出到博客
python main.py --blog ../Firefly-master

# 只导出2024年的说说
python main.py --year 2024 --type shuoshuo

# 排除转发
python main.py --no-forward

# 断点续传
python main.py --resume

# 手动获取Cookie指引
python main.py --login
```

---

## 📁 输出结构

```
qzone_output/
├── posts/
│   ├── 20260501-ss-abc123.md    # 说说
│   └── 20250601-blog-xxx.md     # 日志
└── images/
    └── xxxxxx.jpg
```

---

## 📥 导入博客

以 Firefly 为例：

```bash
# 复制文章
cp qzone_output/posts/*.md your-blog/src/content/posts/
# 复制图片
cp qzone_output/images/* your-blog/src/content/posts/images/
```

然后 `npm run build` 即可。或用 `--blog` 参数一步到位。

---

## 🔧 手动 Cookie

如果自动读取失败：

1. 浏览器打开 https://user.qzone.qq.com/ 并登录
2. `F12` → `Application` → `Cookies` → 全选复制
3. 粘贴到 `qzone_cookie.txt`
4. 重新运行

---

## 🛡️ 限流说明

QQ 空间 API 有频率限制。程序使用指数退避 + 随机抖动策略，自动等待后重试。WAF 拦截（501）会自动等待 45-60 秒。

---

## 🏗️ 项目结构

```
qzone-export/
├── main.py           # CLI入口 + 编排 + 进度管理
├── config.py         # API端点/常量集中管理
├── cookie.py         # 浏览器Cookie提取（Chrome/Edge/Firefox）
├── api.py            # API客户端（多端点failover+退避）
├── downloader.py     # 并发图片下载
├── md_gen.py         # Markdown生成器
└── requirements.txt
```

---

## 📄 License

MIT
