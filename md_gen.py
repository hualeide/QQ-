"""
Markdown 生成器 —— 说说 & 日志 → Firefly/Fuwari 兼容的 Markdown
"""
import re
import logging
from pathlib import Path
from datetime import datetime
from typing import Optional, List, Dict, Any

try:
    from . import config
    from .downloader import download_batch
except ImportError:
    import config
    from downloader import download_batch

logger = logging.getLogger("qzone.md_gen")

# ── Emoji / 特殊内容清理 ─────────────────────────────────

def clean_emoji(text: str) -> str:
    """清理 QQ 空间特殊标记"""
    # QQ 表情代码 [em]e数字[/em]
    text = re.sub(r"\[em\]e\d+\[/em\]", "", text)
    # 自定义表情图片
    text = re.sub(r"\[custom_emojis?\][^\[]*\[/custom_emojis?\]", "", text, flags=re.IGNORECASE)
    # 位置标记
    text = re.sub(r"\[location\][^\[]*\[/location\]", "", text, flags=re.IGNORECASE)
    # 视频标记（保留占位提示）
    text = re.sub(r"\[video\][^\[]*\[/video\]", "📹 [视频]", text, flags=re.IGNORECASE)
    # 多余空行
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def clean_html(text: Optional[str]) -> str:
    """HTML → 纯文本"""
    if not text:
        return ""
    text = re.sub(r"<br\s*/?>", "\n", text)
    text = re.sub(r"<p[^>]*>", "\n", text)
    text = re.sub(r"</p>", "", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"&nbsp;", " ", text)
    text = re.sub(r"&amp;", "&", text)
    text = re.sub(r"&lt;", "<", text)
    text = re.sub(r"&gt;", ">", text)
    text = re.sub(r"&quot;", '"', text)
    return text.strip()


def extract_image_urls(html: Optional[str]) -> List[str]:
    """从 HTML 中提取所有图片 URL"""
    if not html:
        return []
    urls = re.findall(r'<img[^>]+src="([^"]+)"', html)
    return [u for u in urls if u.startswith("http")]


def safe_filename(title: str, max_len: int = 50) -> str:
    """生成安全文件名（去除非法字符 + 长度限制）"""
    title = re.sub(r'[\\/*?:"<>|]', "", title or "")
    title = title.strip()
    if not title:
        return "untitled"
    return title[:max_len]


def _escape_yaml(text: str) -> str:
    """转义 YAML Front Matter 中的特殊字符"""
    return text.replace('"', "'").replace("\n", " ")


# ── 说说 → Markdown ──────────────────────────────────────

def shuoshuo_to_md(item: Dict[str, Any], cookie_str: str) -> Optional[str]:
    """
    单条说说 → Markdown 字符串
    """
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

    # 收集所有图片 URL
    pics = item.get("pic") or []
    pic_urls = []
    for p in pics:
        for key in ["hdurl", "bigurl", "url1", "url2", "url3", "smallurl"]:
            url = p.get(key, "")
            if url and url.startswith("http"):
                pic_urls.append(url)
                break

    # 并发下载图片
    local_images = download_batch(pic_urls, cookie_str, desc=f"说说 {date_str}")

    # 图片 Markdown
    img_md = ""
    first_img = ""
    for local in local_images:
        img_md += f"\n![](./images/{local})\n"
        if not first_img:
            first_img = f"./images/{local}"

    # 视频
    video = item.get("video", {}) or {}
    video_url = video.get("url", "")
    if video_url:
        img_md += f"\n📹 [视频]({video_url})\n"

    # 评论
    comments = item.get("commentlist") or []
    cmt_md = ""
    if comments:
        cmt_md = "\n**💬 Comments:**\n\n"
        for cmt in comments[:50]:  # 最多 50 条评论
            nm = cmt.get("name", cmt.get("nickname", "匿名"))
            txt = clean_html(cmt.get("content", ""))
            txt = clean_emoji(txt)
            if txt:
                cmt_md += f"- **{nm}**: {txt}\n"

    # Front Matter
    title = _escape_yaml(content[:50])
    desc = _escape_yaml(content[:120])
    image_line = f"image: {first_img}\n" if first_img else ""

    location = item.get("location", "")
    loc_line = f"location: {location}\n" if location else ""

    md = (
        f"---\n"
        f'title: "{title}"\n'
        f"published: {date_str}\n"
        f'description: "{desc}"\n'
        f"{image_line}"
        f"{loc_line}"
        f"tags: [shuoshuo]\n"
        f"category: 说说\n"
        f"draft: false\n"
        f"lang: zh-CN\n"
        f"---\n\n"
        f"> {time_str}\n\n"
        f"{content}"
        f"{img_md}\n"
        f"{cmt_md}\n"
        f"---\n"
        f"*from QZone 💭*\n"
    )
    return md


# ── 日志 → Markdown ──────────────────────────────────────

def blog_to_md(blog: Dict[str, Any], detail: Dict[str, Any], cookie_str: str) -> Optional[str]:
    """
    日志 + 正文 → Markdown
    """
    title = clean_html(detail.get("title") or blog.get("title", "untitled"))
    html = detail.get("htmlContent") or detail.get("content", "")
    text = clean_html(html)
    text = clean_emoji(text)

    if not text:
        return None

    ct = blog.get("created_time", 0) or detail.get("created_time", 0)
    dt = datetime.fromtimestamp(ct) if ct else datetime.now()
    date_str = dt.strftime("%Y-%m-%d")
    time_str = dt.strftime("%Y-%m-%d %H:%M")

    cat = blog.get("cateName", "日志")

    # 图片下载
    image_urls = extract_image_urls(html)
    local_images = download_batch(image_urls, cookie_str, desc=f"日志《{title[:30]}》")

    img_md = ""
    first_img = ""
    for local in local_images:
        img_md += f"\n![](./images/{local})\n"
        if not first_img:
            first_img = f"./images/{local}"

    title_clean = _escape_yaml(title[:50])
    image_line = f"image: {first_img}\n" if first_img else ""

    md = (
        f"---\n"
        f'title: "{title_clean}"\n'
        f"published: {date_str}\n"
        f'description: "{_escape_yaml(text[:120])}"\n'
        f"{image_line}"
        f"tags: [blog, {cat}]\n"
        f"category: 日志\n"
        f"draft: false\n"
        f"lang: zh-CN\n"
        f"---\n\n"
        f"> {time_str} | 📂 {cat}\n\n"
        f"{text}"
        f"{img_md}\n"
        f"---\n"
        f"*from QZone 📝*\n"
    )
    return md
