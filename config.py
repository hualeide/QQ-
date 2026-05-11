"""
全局配置 —— API端点、路径常量、限流参数
所有硬编码集中管理，端点支持多备选自动切换
"""
from pathlib import Path
import os

# ── 输出路径 ────────────────────────────────────────────
SCRIPT_DIR = Path(__file__).parent.resolve()
OUTPUT_DIR = SCRIPT_DIR / "qzone_output"
POSTS_DIR = OUTPUT_DIR / "posts"
IMAGES_DIR = OUTPUT_DIR / "images"
PROGRESS_FILE = OUTPUT_DIR / ".progress.json"
LOG_FILE = OUTPUT_DIR / "qzone_export.log"

# ── API 端点（优先级从高到低，自动 failover） ──────────
SHUOSHUO_LIST_ENDPOINTS = [
    "https://user.qzone.qq.com/proxy/domain/taotao.qq.com/cgi-bin/emotion_cgi_msglist_v6",
    "https://h5.qzone.qq.com/proxy/domain/taotao.qq.com/cgi-bin/emotion_cgi_msglist_v6",
]

BLOG_LIST_ENDPOINTS = [
    "https://h5.qzone.qq.com/proxy/domain/qzonestyle.gtimg.cn/qzone/app/blog/v6/bloglist.cgi",
]

BLOG_CONTENT_ENDPOINTS = [
    "https://h5.qzone.qq.com/proxy/domain/qzonestyle.gtimg.cn/qzone/app/blog/v6/blogcontent.cgi",
]

# ── 请求配置 ────────────────────────────────────────────
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

REQUEST_TIMEOUT = 25
MAX_RETRIES = 8

# ── 限流策略：指数退避 + 随机抖动 ─────────────────────
BASE_BACKOFF = 5         # 基础等待秒数
MAX_BACKOFF = 180        # 最大等待秒数
BACKOFF_MULTIPLIER = 2   # 指数因子
JITTER_RANGE = (0, 8)    # 随机抖动范围(秒)

WAF_WAIT = 45            # WAF 501 拦截等待

# ── 下载配置 ────────────────────────────────────────────
DOWNLOAD_WORKERS = 8     # 图片并发下载线程数
MIN_IMAGE_SIZE = 200     # 最小图片字节数，低于此视为无效

# ── 分页配置 ────────────────────────────────────────────
SHUOSHUO_PAGE_SIZE = 40
BLOG_PAGE_SIZE = 20

# ── 支持的媒体类型 ──────────────────────────────────────
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi"}
