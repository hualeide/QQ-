"""
🔥 QZone Export —— 一键抓取 QQ 空间内容 → 博客 Markdown

用法:
  python main.py                          # 自动读 Cookie，交互输入 QQ 号
  python main.py 1234567890                # 指定 QQ 号
  python main.py --blog ../Firefly-master  # 直接输出到博客
  python main.py --year 2024               # 只导出 2024 年
  python main.py --type shuoshuo           # 只导出说说
  python main.py --resume                  # 断点续传
"""
import sys
import json
import time
import logging
import argparse
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, Any, List

try:
    from . import config
    from . import cookie as cookie_mod
    from . import api
    from . import downloader
    from . import md_gen
except ImportError:
    import config
    import cookie as cookie_mod
    import api
    import downloader
    import md_gen


# ── 日志 ────────────────────────────────────────────────

def setup_logging(verbose: bool = False):
    """配置双通道日志：控制台 + 文件"""
    config.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    level = logging.DEBUG if verbose else logging.INFO

    fmt = logging.Formatter(
        "%(asctime)s [%(levelname)-7s] %(name)s - %(message)s",
        datefmt="%H:%M:%S"
    )
    console_fmt = logging.Formatter("%(message)s")

    fh = logging.FileHandler(config.LOG_FILE, encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(fmt)

    ch = logging.StreamHandler()
    ch.setLevel(level)
    ch.setFormatter(console_fmt)

    root = logging.getLogger("qzone")
    root.setLevel(logging.DEBUG)
    root.handlers.clear()
    root.addHandler(fh)
    root.addHandler(ch)

    return logging.getLogger("qzone")


# ── 进度管理 ────────────────────────────────────────────

class ProgressTracker:
    """断点续传进度管理器"""

    def __init__(self, qq: str):
        self.qq = qq
        self.file = config.PROGRESS_FILE
        self.data = self._load()

    def _load(self) -> Dict[str, Any]:
        if self.file.exists():
            try:
                with open(self.file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError):
                pass
        return {
            "qq": self.qq,
            "shuoshuo_done": 0,
            "shuoshuo_total": 0,
            "shuoshuo_last_tid": "",
            "blog_done": 0,
            "blog_total": 0,
            "blog_last_id": "",
            "exported_files": [],
            "last_update": "",
        }

    def save(self):
        self.data["last_update"] = datetime.now().isoformat()
        self.file.parent.mkdir(parents=True, exist_ok=True)
        with open(self.file, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)

    def mark_shuoshuo_done(self, count: int, last_tid: str = ""):
        self.data["shuoshuo_done"] = count
        if last_tid:
            self.data["shuoshuo_last_tid"] = last_tid
        self.save()

    def mark_blog_done(self, count: int, last_id: str = ""):
        self.data["blog_done"] = count
        if last_id:
            self.data["blog_last_id"] = last_id
        self.save()

    def add_exported(self, filename: str):
        self.data["exported_files"].append(filename)
        self.save()

    def reset(self):
        self.data = {
            "qq": self.qq,
            "shuoshuo_done": 0,
            "shuoshuo_total": 0,
            "shuoshuo_last_tid": "",
            "blog_done": 0,
            "blog_total": 0,
            "blog_last_id": "",
            "exported_files": [],
            "last_update": "",
        }
        if self.file.exists():
            self.file.unlink()


# ── 筛选器 ──────────────────────────────────────────────

def filter_by_year(items: List[Dict], year: int, time_key: str = "created_time") -> List[Dict]:
    """按年份筛选"""
    return [
        i for i in items
        if (ct := i.get(time_key, 0)) and datetime.fromtimestamp(ct).year == year
    ]


def filter_by_type(items: List[Dict], include_forward: bool = True) -> List[Dict]:
    """筛选原创说说（排除转发）"""
    if include_forward:
        return items
    return [i for i in items if not i.get("rt_tid") and not i.get("forward")]


# ── 反爬轮询间隔 ────────────────────────────────────────

def polite_pause():
    """请求间礼貌间隔，模拟人类行为"""
    time.sleep(0.3)


# ── 说说抓取（全量，一条不漏） ──────────────────────────

def fetch_all_shuoshuo(qq: str, cookie_str: str, progress: ProgressTracker) -> List[Dict]:
    """
    抓取全部说说 —— 绝不漏一条

    策略：
    1. 主端点大批量抓取（page_size=50）
    2. tid 去重，防止 API 返回重叠
    3. 从响应中提取 total 字段，交叉校验
    4. 若条数不达 total，换备选端点接力
    5. 空页连续 2 次才终止（防止网络抖动误判结束）
    """
    logger = logging.getLogger("qzone")

    logger.info("")
    logger.info("=" * 55)
    logger.info("  [说说] 正在全量抓取（一条不漏）...")
    logger.info("=" * 55)

    # 策略列表：端点 × page_size
    strategies = [
        (config.SHUOSHUO_LIST_ENDPOINTS, 50),
        (config.SHUOSHUO_LIST_ENDPOINTS, 40),
    ]

    seen_tids = set()
    all_items = []
    api_total = None

    for endpoints, page_size in strategies:
        if api_total and len(all_items) >= api_total:
            break

        pos = 0
        prev_count = len(all_items)
        empty_streak = 0

        while True:
            params = {"uin": qq, "pos": pos, "num": page_size}
            data = api.api_request(
                endpoints, params, cookie_str,
                context=f"说说 p{page_size} pos={pos}"
            )

            # 提取 batch
            batch = (
                data.get("msglist")
                or data.get("data", {}).get("msglist")
                or data.get("list")
                or []
            )

            # 提取 API 报告的总数
            if api_total is None:
                api_total = (
                    data.get("total")
                    or data.get("data", {}).get("total")
                    or data.get("count")
                    or data.get("data", {}).get("count")
                )
                if api_total:
                    try:
                        api_total = int(api_total)
                        logger.info(f"  [i] API 报告总数: {api_total} 条")
                    except (ValueError, TypeError):
                        api_total = None

            # 去重
            new_in_batch = 0
            for item in batch:
                tid = item.get("tid", "")
                if tid and tid in seen_tids:
                    continue
                if tid:
                    seen_tids.add(tid)
                all_items.append(item)
                new_in_batch += 1

            page = pos // page_size + 1
            bar_len = min(page, 30)
            bar = "#" * bar_len + "-" * max(0, 30 - bar_len)

            if api_total:
                pct = min(100, len(all_items) * 100 // api_total)
                logger.info(f"  [{bar}] p{page} +{new_in_batch} | {len(all_items)}/{api_total} ({pct}%)")
            else:
                logger.info(f"  [{bar}] p{page} +{new_in_batch} | total={len(all_items)}")

            progress.mark_shuoshuo_done(
                len(all_items),
                batch[-1].get("tid", "") if batch else ""
            )

            # ── 终止判断 ──
            if len(batch) == 0:
                empty_streak += 1
                if empty_streak >= 2:
                    break
                polite_pause()
                continue
            else:
                empty_streak = 0

            # 本页全重复
            if new_in_batch == 0 and len(batch) > 0:
                logger.info(f"  [!] 本页 {len(batch)} 条全部重复，已到底")
                break

            # API 明确说没有了
            hasmore = data.get("hasmore", data.get("data", {}).get("hasmore", None))
            if hasmore is not None and not hasmore:
                break
            if data.get("code", -1) == -4001:
                break

            # 不足一页
            if len(batch) < page_size:
                break

            pos += len(batch)
            polite_pause()

        gained = len(all_items) - prev_count
        logger.info(f"  -- 本轮获得 {gained} 条 (累计 {len(all_items)})")

        if api_total and len(all_items) >= api_total:
            break

    # 最终校验
    if api_total and len(all_items) < api_total:
        gap = api_total - len(all_items)
        logger.warning(f"  [!] 可能存在遗漏: API报告{api_total}条, 实际{len(all_items)}条 (差{gap})")
        logger.warning(f"  [i] 原因可能: 私密说说、已删除、或API限制旧数据")
    elif api_total and len(all_items) >= api_total:
        logger.info(f"  [OK] 全部抓取! 与API报告总数 {api_total} 一致")
    else:
        logger.info(f"  [OK] 抓取完成 (API未报告总数)")

    logger.info(f"")
    logger.info(f"  >>> 说说抓取完成: 共 {len(all_items)} 条 <<<")
    return all_items


# ── 日志抓取 ────────────────────────────────────────────

def fetch_all_blogs(qq: str, cookie_str: str, progress: ProgressTracker) -> List[Dict]:
    """抓取全部日志列表"""
    logger = logging.getLogger("qzone")
    logger.info("")
    logger.info("=" * 55)
    logger.info("  [日志] 正在抓取...")
    logger.info("=" * 55)

    blogs = []
    pos = 0

    while True:
        params = {"uin": qq, "pos": pos, "num": config.BLOG_PAGE_SIZE}
        data = api.api_request(
            config.BLOG_LIST_ENDPOINTS,
            params, cookie_str,
            context=f"日志列表 pos={pos}"
        )

        batch = []
        if isinstance(data.get("data"), dict):
            batch = data["data"].get("list", [])
        elif isinstance(data.get("data"), list):
            batch = data["data"]
        batch = batch or data.get("list", [])

        blogs.extend(batch)
        logger.info(f"  pos={pos}: +{len(batch)} (共 {len(blogs)} 篇)")

        progress.mark_blog_done(len(blogs), batch[-1].get("blogId", "") if batch else "")

        if len(batch) < config.BLOG_PAGE_SIZE:
            break

        pos += len(batch)
        polite_pause()

    logger.info(f"")
    logger.info(f"  >>> 日志列表抓取完成: 共 {len(blogs)} 篇 <<<")
    return blogs


def fetch_blog_detail(blog_id: str, qq: str, cookie_str: str) -> Dict[str, Any]:
    """抓取单篇日志正文"""
    params = {"uin": qq, "blogid": blog_id}
    data = api.api_request(
        config.BLOG_CONTENT_ENDPOINTS,
        params, cookie_str,
        context=f"日志内容 blogid={blog_id}"
    )
    return data.get("data", {})


# ── 主导出流程 ──────────────────────────────────────────

def export_all(
    qq: str,
    cookie_str: str,
    year: Optional[int] = None,
    export_type: Optional[str] = None,
    include_forward: bool = True,
    resume: bool = False,
):
    """一键导出全部内容"""
    logger = logging.getLogger("qzone")

    config.POSTS_DIR.mkdir(parents=True, exist_ok=True)
    config.IMAGES_DIR.mkdir(parents=True, exist_ok=True)

    logger.info("")
    logger.info("=" * 55)
    logger.info("  QZone Export - QQ空间内容导出")
    logger.info("=" * 55)
    logger.info(f"  QQ: {qq}")
    logger.info(f"  文章 -> {config.POSTS_DIR}")
    logger.info(f"  图片 -> {config.IMAGES_DIR}")
    if year:
        logger.info(f"  年份: {year}")
    if export_type:
        logger.info(f"  类型: {export_type}")
    logger.info("=" * 55)

    progress = ProgressTracker(qq)
    if not resume:
        progress.reset()

    count = 0

    # ── 导出说说 ──
    if not export_type or export_type == "shuoshuo":
        shuoshuo_list = fetch_all_shuoshuo(qq, cookie_str, progress)
        if year:
            shuoshuo_list = filter_by_year(shuoshuo_list, year)
        shuoshuo_list = filter_by_type(shuoshuo_list, include_forward)

        logger.info(f"")
        logger.info(f"  生成说说 Markdown ({len(shuoshuo_list)} 条)...")
        for i, item in enumerate(shuoshuo_list):
            md = md_gen.shuoshuo_to_md(item, cookie_str)
            if not md:
                continue

            ct = item.get("created_time", 0)
            date = datetime.fromtimestamp(ct).strftime("%Y%m%d") if ct else "00000000"
            tid = item.get("tid", str(i))
            fname = f"{date}-ss-{tid}.md"

            path = config.POSTS_DIR / fname
            with open(path, "w", encoding="utf-8") as f:
                f.write(md)

            progress.add_exported(fname)
            count += 1

            if (i + 1) % 50 == 0:
                logger.info(f"    进度: {i+1}/{len(shuoshuo_list)}")

        logger.info(f"  [OK] 说说导出完成: {count} 篇")

    # ── 导出日志 ──
    if not export_type or export_type == "blog":
        blogs = fetch_all_blogs(qq, cookie_str, progress)
        if year:
            blogs = filter_by_year(blogs, year)

        blog_count = 0
        logger.info(f"")
        logger.info(f"  生成日志 Markdown ({len(blogs)} 篇)...")

        for i, blog in enumerate(blogs):
            bid = blog.get("blogId") or blog.get("blogid", str(i))
            title = blog.get("title", str(bid))[:30]
            logger.info(f"  [{i+1}/{len(blogs)}] 下载: {title}...")

            try:
                detail = fetch_blog_detail(bid, qq, cookie_str)
                if not detail:
                    logger.warning(f"    [!] 正文为空，跳过")
                    continue
            except Exception as e:
                logger.error(f"    [X] 下载失败: {e}")
                continue

            md = md_gen.blog_to_md(blog, detail, cookie_str)
            if not md:
                continue

            ct = blog.get("created_time", 0)
            date = datetime.fromtimestamp(ct).strftime("%Y%m%d") if ct else "00000000"
            title_safe = md_gen.safe_filename(blog.get("title", str(bid)))
            fname = f"{date}-blog-{title_safe}-{bid}.md"

            path = config.POSTS_DIR / fname
            with open(path, "w", encoding="utf-8") as f:
                f.write(md)

            progress.add_exported(fname)
            blog_count += 1
            polite_pause()

        count += blog_count
        logger.info(f"  [OK] 日志导出完成: {blog_count} 篇")

    # ── 汇总 ──
    total = count
    img_count = len(list(config.IMAGES_DIR.glob("*"))) if config.IMAGES_DIR.exists() else 0

    logger.info("")
    logger.info("=" * 55)
    logger.info(f"  [DONE] 导出完成! 共 {total} 篇文章")
    logger.info(f"  输出目录: {config.OUTPUT_DIR}")
    logger.info("-" * 55)
    logger.info(f"  文章: posts/ ({total} 篇)")
    logger.info(f"  图片: images/ ({img_count} 张)")
    logger.info(f"  日志: {config.LOG_FILE}")
    logger.info("-" * 55)
    logger.info(f"  导入博客 (Firefly/Fuwari):")
    logger.info(f"    posts/*.md  -> 博客 src/content/posts/")
    logger.info(f"    images/*    -> 博客 src/content/posts/images/")
    logger.info(f"    或用 --blog 参数一步到位")
    logger.info("=" * 55)

    if config.PROGRESS_FILE.exists():
        config.PROGRESS_FILE.unlink()


# ── CLI 入口 ────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        prog="qzone-export",
        description="QQ空间内容一键导出 -> Firefly/Fuwari 博客 Markdown",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python main.py                           # 自动读Cookie，交互输入QQ
  python main.py 1234567890                 # 指定QQ
  python main.py --blog ../Firefly-master   # 直出博客
  python main.py --year 2024 --type blog    # 只导2024年日志
  python main.py --resume                   # 断点续传
        """
    )
    parser.add_argument("qq", nargs="?", default=None, help="QQ号码")
    parser.add_argument("--blog", metavar="PATH", help="博客路径")
    parser.add_argument("--year", type=int, help="只导出指定年份")
    parser.add_argument("--type", choices=["shuoshuo", "blog"], help="导出类型")
    parser.add_argument("--no-forward", action="store_true", help="排除转发")
    parser.add_argument("--resume", action="store_true", help="断点续传")
    parser.add_argument("--verbose", "-v", action="store_true", help="详细日志")
    parser.add_argument("--login", action="store_true", help="手动Cookie指引")

    args = parser.parse_args()

    if args.login:
        print("")
        print("=" * 55)
        print("  手动获取 Cookie:")
        print("  1. 浏览器打开 https://user.qzone.qq.com/ 并登录")
        print("  2. F12 -> Application -> Cookies -> 全选复制")
        print(f"  3. 粘贴到: {config.SCRIPT_DIR / 'qzone_cookie.txt'}")
        print("  4. 重新运行")
        print("=" * 55)
        return

    setup_logging(args.verbose)

    if args.blog:
        blog = Path(args.blog).resolve()
        config.POSTS_DIR = blog / "src" / "content" / "posts"
        config.IMAGES_DIR = config.POSTS_DIR / "images"
        config.OUTPUT_DIR = config.POSTS_DIR.parent
        print(f"[i] 输出到博客: {config.POSTS_DIR}")

    qq = args.qq
    if not qq:
        qq = input("请输入 QQ 号: ").strip()
    if not qq:
        print("[X] 请提供 QQ 号")
        sys.exit(1)

    cookie = cookie_mod.load_cookie()
    export_all(
        qq=qq,
        cookie_str=cookie,
        year=args.year,
        export_type=args.type,
        include_forward=not args.no_forward,
        resume=args.resume,
    )


if __name__ == "__main__":
    main()
