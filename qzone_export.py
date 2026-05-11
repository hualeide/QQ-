"""
QQ 空间内容导出工具
一键抓取说说 + 日志 + 图片 + 评论，生成 Firefly / Fuwari 博客兼容 Markdown

用法:
  python qzone_export.py                  → 自动读取浏览器 Cookie 并导出
  python qzone_export.py QQ号             → 指定 QQ 号导出
  python qzone_export.py login            → 手动获取 Cookie 指引
  python qzone_export.py --blog ../Firefly-master  → 直接输出到博客目录

输出: ./qzone_output/posts/ (Markdown) + ./qzone_output/images/ (图片)
      或 --blog 指定博客的 src/content/posts/ 目录

Cookie 来源优先级:
  1. 同目录下的 qzone_cookie.txt
  2. Chrome 浏览器自动读取
  3. Edge 浏览器自动读取
  4. Firefox 浏览器自动读取
"""

import json
import os
import re
import sys
import time
import hashlib
import sqlite3
import shutil
from pathlib import Path
from datetime import datetime

# ── 依赖检查 ────────────────────────────────────────────
try:
    import requests
except ImportError:
    os.system(f"{sys.executable} -m pip install requests -q")
    import requests

# ── 路径配置 ────────────────────────────────────────────
SCRIPT_DIR = Path(__file__).parent
OUTPUT_DIR = SCRIPT_DIR / "qzone_output"
POSTS_DIR = OUTPUT_DIR / "posts"
IMAGES_DIR = OUTPUT_DIR / "images"

def set_blog_output(blog_path):
    """将输出路径设为 Firefly/Fuwari 博客的 content 目录"""
    global OUTPUT_DIR, POSTS_DIR, IMAGES_DIR
    blog = Path(blog_path).resolve()
    POSTS_DIR = blog / "src" / "content" / "posts"
    IMAGES_DIR = POSTS_DIR / "images"
    OUTPUT_DIR = POSTS_DIR.parent  # 指向 content 目录

# ── Cookie 读取 ─────────────────────────────────────────
def load_cookie():
    """多源自动获取 QQ 空间 Cookie"""
    # 1. 同目录文本文件
    cf = SCRIPT_DIR / "qzone_cookie.txt"
    if cf.exists():
        with open(cf, "r", encoding="utf-8") as f:
            cookie = f.read().strip()
            if "p_skey=" in cookie:
                return cookie

    # 2. 自动读浏览器
    print("\n[自动] 尝试从浏览器读取 Cookie...")
    for name, fn in [("Chrome", get_chrome), ("Edge", get_edge), ("Firefox", get_firefox)]:
        try:
            cookie = fn()
            if cookie and "p_skey=" in cookie:
                print(f"  OK 从 {name} 读取成功")
                return cookie
        except Exception as e:
            print(f"  - {name}: {e}")

    # 3. 手动指引
    print("\n[手动] 请:")
    print("  1. 浏览器打开 https://user.qzone.qq.com/ 并登录")
    print("  2. F12 -> Application -> Cookies -> 全选复制")
    print("  3. 粘贴到本目录 qzone_cookie.txt")
    sys.exit(1)


def get_chrome():
    base = Path(os.environ["LOCALAPPDATA"]) / "Google" / "Chrome" / "User Data"
    return _read_chromium("Chrome", base)


def get_edge():
    base = Path(os.environ["LOCALAPPDATA"]) / "Microsoft" / "Edge" / "User Data"
    return _read_chromium("Edge", base)


def _read_chromium(name, base):
    db_path = base / "Default" / "Network" / "Cookies"
    if not db_path.exists():
        db_path = base / "Default" / "Cookies"
    if not db_path.exists():
        raise FileNotFoundError("Cookies file not found")

    # 复制到临时文件避免锁定
    tmp = Path(os.environ.get("TEMP", ".")) / f"qz_cookies_{name.lower()}.db"
    shutil.copy2(db_path, tmp)

    try:
        conn = sqlite3.connect(str(tmp))
        rows = conn.execute(
            "SELECT name, value FROM cookies WHERE host_key LIKE '%qzone.qq.com%' OR host_key LIKE '%qq.com%'"
        ).fetchall()
        conn.close()
    finally:
        tmp.unlink(missing_ok=True)

    cookies = {n: v for n, v in rows}
    required = ["p_skey", "uin", "skey"]
    for r in required:
        if r not in cookies:
            raise Exception(f"Cookie 不完整，缺少 {r}")
    return "; ".join(f"{n}={v}" for n, v in cookies.items())


def get_firefox():
    appdata = Path(os.environ["APPDATA"]) / "Mozilla" / "Firefox" / "Profiles"
    prof_dirs = list(appdata.glob("*.default*"))
    if not prof_dirs:
        raise FileNotFoundError("Firefox profile not found")

    db_path = prof_dirs[0] / "cookies.sqlite"
    if not db_path.exists():
        raise FileNotFoundError("cookies.sqlite not found")

    tmp = db_path.with_name("qz_cookies_firefox.db")
    shutil.copy2(db_path, tmp)

    try:
        conn = sqlite3.connect(str(tmp))
        rows = conn.execute(
            "SELECT name, value FROM moz_cookies WHERE host LIKE '%qzone.qq.com%' OR host LIKE '%qq.com%'"
        ).fetchall()
        conn.close()
    finally:
        tmp.unlink(missing_ok=True)

    cookies = {n: v for n, v in rows}
    required = ["p_skey", "uin", "skey"]
    for r in required:
        if r not in cookies:
            raise Exception(f"Cookie 不完整，缺少 {r}")
    return "; ".join(f"{n}={v}" for n, v in cookies.items())


# ── 核心工具 ────────────────────────────────────────────
def get_g_tk(cookie_str):
    """从 Cookie 计算 g_tk 签名"""
    for key in ["p_skey", "skey"]:
        m = re.search(f"{key}=([^;]+)", cookie_str)
        if m:
            h = 5381
            for c in m.group(1):
                h = (h << 5) + h + ord(c)
            return h & 0x7FFFFFFF
    raise Exception("Cookie 缺少 p_skey/skey，请重新登录 QQ 空间")


def api_request(url, params, cookie_str, method="GET", retries=5):
    """通用 API 请求，带重试和限流处理"""
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Referer": "https://user.qzone.qq.com/",
        "Cookie": cookie_str,
    }
    params["g_tk"] = get_g_tk(cookie_str)
    params["format"] = "json"

    for attempt in range(retries):
        try:
            if method == "GET":
                resp = requests.get(url, params=params, headers=headers, timeout=20)
            else:
                resp = requests.post(url, data=params, headers=headers, timeout=20)

            # 处理 WAF 拦截
            if resp.status_code == 501:
                print("  [WAF] 触发安全拦截，等待 30 秒...")
                time.sleep(30)
                continue

            # 去除 JSONP 包装
            text = re.sub(r"^_Callback\(", "", resp.text)
            text = re.sub(r"\);?\s*$", "", text)

            data = json.loads(text)
            code = data.get("code", -1)

            if code == -10000:
                wait = 10 * (attempt + 1)
                print(f"  [限流] 等待 {wait}s 后重试 (第 {attempt+1}/{retries} 次)...")
                time.sleep(wait)
                continue

            return data

        except json.JSONDecodeError:
            print(f"  [JSON] 解析失败: {resp.text[:100]}...")
            time.sleep(5)
            continue
        except Exception as e:
            print(f"  [网络] {e}，重试中...")
            time.sleep(3)
            continue

    return {"code": -1, "message": "max retries exceeded"}


# ── 数据抓取 ────────────────────────────────────────────
def fetch_shuoshuo(qq, cookie_str):
    """抓取全部说说（含评论）"""
    print("\n" + "═" * 50)
    print("  💬 正在抓取「说说」...")
    print("═" * 50)

    url = "https://user.qzone.qq.com/proxy/domain/taotao.qq.com/cgi-bin/emotion_cgi_msglist_v6"
    items = []
    pos = 0

    while True:
        data = api_request(url, {"uin": qq, "pos": pos, "num": 40}, cookie_str)
        batch = data.get("msglist") or []

        items.extend(batch)
        page = pos // 40 + 1
        bar = "▓" * min(page, 25) + "░" * max(0, 25 - min(page, 25))
        print(f"  [{bar}] 第{page}页 +{len(batch)}条 (共{len(items)}条)")

        if len(batch) < 40 or data.get("code") != 0:
            break
        pos += len(batch)
        time.sleep(0.5)

    print(f"\n  ✅ 说说抓取完成：共 {len(items)} 条")
    return items


def fetch_blogs(qq, cookie_str):
    """抓取日志列表"""
    print("\n" + "═" * 50)
    print("  📝 正在抓取「日志」...")
    print("═" * 50)

    url = "https://h5.qzone.qq.com/proxy/domain/qzonestyle.gtimg.cn/qzone/app/blog/v6/bloglist.cgi"
    blogs = []
    pos = 0

    while True:
        params = {"uin": qq, "pos": pos, "num": 20, "format": "json"}
        data = api_request(url, params, cookie_str)
        batch = data.get("data", {}).get("list", []) if isinstance(data.get("data"), dict) else (data.get("list") or [])

        blogs.extend(batch)
        print(f"  pos={pos}: +{len(batch)} (total {len(blogs)})")

        if len(batch) < 20:
            break
        pos += len(batch)
        time.sleep(0.5)

    print(f"\n  ✅ 日志抓取完成：共 {len(blogs)} 篇")
    return blogs


def fetch_blog_content(blog_id, qq, cookie_str):
    """抓取单篇日志正文"""
    url = "https://h5.qzone.qq.com/proxy/domain/qzonestyle.gtimg.cn/qzone/app/blog/v6/blogcontent.cgi"
    data = api_request(url, {"uin": qq, "blogid": blog_id}, cookie_str)
    return data.get("data", {})


# ── 图片下载 ────────────────────────────────────────────
def download_image(url, cookie_str):
    """下载图片到本地，返回文件名"""
    if not url or not url.startswith("http"):
        return None

    url_clean = url.split("?")[0]
    ext = ".jpg"
    if ".png" in url_clean.lower():
        ext = ".png"
    elif ".gif" in url_clean.lower():
        ext = ".gif"

    name = hashlib.md5(url.encode()).hexdigest()[:12] + ext
    path = IMAGES_DIR / name
    if path.exists():
        return name

    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Referer": "https://user.qzone.qq.com/",
        }
        resp = requests.get(url, headers=headers, timeout=15)
        if resp.status_code == 200 and len(resp.content) > 100:
            with open(path, "wb") as f:
                f.write(resp.content)
            return name
    except Exception as e:
        print(f"    img fail: {url[:60]}... ({e})")

    return None


# ── 文本处理 ────────────────────────────────────────────
def clean_html(text):
    """去掉 HTML 标签，<br> 转行"""
    text = re.sub(r"<br\s*/?>", "\n", text or "")
    text = re.sub(r"<[^>]+>", "", text)
    return text.strip()


def extract_images(html, cookie_str):
    """从 HTML 中提取并下载图片"""
    urls = re.findall(r'<img[^>]+src="([^"]+)"', html or "")
    results = []
    for url in urls:
        if url.startswith("http"):
            local = download_image(url, cookie_str)
            if local:
                results.append(local)
    return results


def safe_filename(title):
    """生成安全文件名"""
    title = re.sub(r'[\\/*?:"<>|]', "", title or "")
    return title.strip()[:40] or "untitled"


# ── Markdown 生成 ────────────────────────────────────────
def clean_emoji(text):
    """清理 QQ 表情代码 [em]eXXX[/em]"""
    return re.sub(r"\[em\]e\d+\[/em\]", "", text)


def shuoshuo_md(item, cookie_str):
    """单条说说 → Markdown"""
    content = clean_html(item.get("content", ""))
    content = clean_emoji(content)
    if not content:
        return None

    ct = item.get("created_time", 0)
    if not ct:
        return None
    dt = datetime.fromtimestamp(ct)
    date_str = dt.strftime("%Y-%m-%d")
    time_str = dt.strftime("%Y-%m-%d %H:%M")

    # 图片
    pics = item.get("pic") or []
    img_md = ""
    first_img = ""
    for p in pics:
        for key in ["hdurl", "bigurl", "url1", "url2", "url3", "smallurl"]:
            url = p.get(key, "")
            if url and url.startswith("http"):
                local = download_image(url, cookie_str)
                if local:
                    if not first_img:
                        first_img = f"./images/{local}"
                    img_md += f"\n![](./images/{local})\n"
                break

    # 评论
    comments = item.get("commentlist") or []
    cmt_md = ""
    if comments:
        cmt_md = "\n**Comments:**\n\n"
        for cmt in comments:
            nm = cmt.get("name", "anon")
            txt = clean_html(cmt.get("content", ""))
            txt = clean_emoji(txt)
            cmt_md += f"- **{nm}**: {txt}\n"

    # 标题 & 描述
    title = content.strip()[:50].replace('"', "'").replace(":", " -")
    desc = content.strip()[:120].replace('"', "'")
    image_line = f"image: {first_img}\n" if first_img else ""

    md = (
        f"---\n"
        f'title: "{title}"\n'
        f"published: {date_str}\n"
        f'description: "{desc}"\n'
        f"{image_line}"
        f"tags: [shuoshuo]\n"
        f"category: 说说\n"
        f"draft: false\n"
        f"---\n"
        f"> {time_str}\n\n"
        f"{content}"
        f"{img_md}\n"
        f"{cmt_md}\n"
        f"---\n"
        f"*from QZone*\n"
    )
    return md


def blog_md(blog, detail, cookie_str):
    """日志 → Markdown"""
    title = clean_html(detail.get("title") or blog.get("title", "untitled"))
    html = detail.get("htmlContent") or detail.get("content", "")
    text = clean_html(html)
    text = clean_emoji(text)

    ct = blog.get("created_time", 0) or detail.get("created_time", 0)
    dt = datetime.fromtimestamp(ct) if ct else datetime.now()
    date_str = dt.strftime("%Y-%m-%d")
    time_str = dt.strftime("%Y-%m-%d %H:%M")

    cat = blog.get("cateName", "blog")

    # 提取并下载图片
    images = extract_images(html, cookie_str)
    img_md = ""
    first_img = ""
    for local in images:
        if not first_img:
            first_img = f"./images/{local}"
        img_md += f"\n![](./images/{local})\n"

    title_clean = title[:50].replace('"', "'").replace(":", " -")
    image_line = f"image: {first_img}\n" if first_img else ""

    md = (
        f"---\n"
        f'title: "{title_clean}"\n'
        f"published: {date_str}\n"
        f'description: "{title[:120]}"\n'
        f"{image_line}"
        f"tags: [blog, {cat}]\n"
        f"category: 日志\n"
        f"draft: false\n"
        f"---\n"
        f"> {time_str}  |  {cat}\n\n"
        f"{text}"
        f"{img_md}\n"
        f"---\n"
        f"*from QZone blog*\n"
    )
    return md


# ── 主流程 ───────────────────────────────────────────────
def export_all(qq, cookie_str):
    """一键导出全部内容"""
    POSTS_DIR.mkdir(parents=True, exist_ok=True)
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)

    print("\n" + "═" * 50)
    print("  🔥 QZone Export - QQ空间内容导出")
    print("═" * 50)
    print(f"  🔑 已连接  |  QQ: {qq}")
    print(f"  📁 输出到  |  {POSTS_DIR}")
    print("═" * 50)

    count = 0

    # ── 说说 ──
    shuoshuo_list = fetch_shuoshuo(qq, cookie_str)
    for item in shuoshuo_list:
        md = shuoshuo_md(item, cookie_str)
        if not md:
            continue
        ct = item.get("created_time", 0)
        date = datetime.fromtimestamp(ct).strftime("%Y%m%d") if ct else "00000000"
        tid = item.get("tid", "0")
        fname = f"{date}-ss-{tid}.md"
        with open(POSTS_DIR / fname, "w", encoding="utf-8") as f:
            f.write(md)
        count += 1

    # ── 日志 ──
    blogs = fetch_blogs(qq, cookie_str)
    for blog in blogs:
        bid = blog.get("blogId") or blog.get("blogid", "0")
        print(f"  📄 正在下载: {blog.get('title', bid)[:30]}...")
        try:
            detail = fetch_blog_content(bid, qq, cookie_str)
            if not detail:
                continue
        except Exception as e:
            print(f"  blog fetch failed: {e}")
            continue

        md = blog_md(blog, detail, cookie_str)
        ct = blog.get("created_time", 0)
        date = datetime.fromtimestamp(ct).strftime("%Y%m%d") if ct else "00000000"
        fname = f"{date}-blog-{bid}.md"
        with open(POSTS_DIR / fname, "w", encoding="utf-8") as f:
            f.write(md)
        count += 1

    # ── 结果 ──
    print("\n" + "═" * 50)
    print(f"  🎉 导出完成！共 {count} 篇文章")
    print(f"  📁 输出目录：{OUTPUT_DIR}")
    print("─" * 50)
    print(f"  📝 文章 → posts/ 目录 ({count} 篇)")
    if IMAGES_DIR.exists():
        img_count = len(list(IMAGES_DIR.glob("*")))
        print(f"  🖼️  图片 → images/ 目录 ({img_count} 张)")
    print("─" * 50)
    print(f"  💡 导入博客：")
    print(f"     posts/*.md   → 博客 src/content/posts/")
    print(f"     images/*     → 博客 src/content/posts/images/")
    print(f"  或直接用 --blog 参数一步到位")
    print("═" * 50)


# ── 入口 ─────────────────────────────────────────────────
if __name__ == "__main__":
    # 解析参数
    args = sys.argv[1:]
    blog_path = None
    qq = None

    i = 0
    while i < len(args):
        if args[i] == "--blog" and i + 1 < len(args):
            blog_path = args[i + 1]
            i += 2
        elif args[i] == "login":
            print("\n=== Manual Cookie ===")
            print("1. Open https://user.qzone.qq.com/ in browser, login")
            print("2. F12 -> Application -> Cookies -> select all, copy")
            print("3. Paste into qzone_cookie.txt next to this script")
            print("\nOtherwise just run: python qzone_export.py")
            print("It will auto-read cookies from Chrome/Edge/Firefox.\n")
            sys.exit(0)
        elif not args[i].startswith("--"):
            qq = args[i]
            i += 1
        else:
            i += 1

    if blog_path:
        set_blog_output(blog_path)
        print(f"[Info] 输出到博客: {POSTS_DIR}")

    if not qq:
        qq = input("QQ number: ").strip()

    if not qq:
        print("请提供 QQ 号")
        sys.exit(1)

    cookie = load_cookie()
    export_all(qq, cookie)
