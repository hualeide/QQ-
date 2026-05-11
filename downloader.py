"""
并发图片/视频下载器
- ThreadPoolExecutor 多线程下载
- 断点续传（基于文件哈希）
- 自动去重
"""
import hashlib
import logging
import time
from pathlib import Path
from typing import Optional, List, Tuple
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests

try:
    from . import config
except ImportError:
    import config

logger = logging.getLogger("qzone.downloader")


def _hash_url(url: str) -> str:
    """URL → 短哈希文件名前缀"""
    return hashlib.md5(url.encode()).hexdigest()[:12]


def _get_ext(url: str) -> str:
    """从 URL 推断文件扩展名"""
    url_lower = url.split("?")[0].lower()
    for ext in config.IMAGE_EXTENSIONS:
        if ext in url_lower:
            return ext
    for ext in config.VIDEO_EXTENSIONS:
        if ext in url_lower:
            return ext
    return ".jpg"  # 默认


def _download_single(url: str, cookie_str: str, dest_dir: Path) -> Optional[str]:
    """
    下载单个文件，返回本地文件名（含扩展名）。
    已存在的文件跳过（断点续传）。
    """
    if not url or not url.startswith("http"):
        return None

    url_clean = url.split("?")[0]
    ext = _get_ext(url)
    name = _hash_url(url) + ext
    path = dest_dir / name

    # 断点续传：已存在且大小正常则跳过
    if path.exists() and path.stat().st_size > config.MIN_IMAGE_SIZE:
        return name

    try:
        headers = {
            "User-Agent": config.USER_AGENT,
            "Referer": "https://user.qzone.qq.com/",
        }
        resp = requests.get(url, headers=headers, timeout=20, stream=True)
        if resp.status_code == 200:
            content = resp.content
            if len(content) > config.MIN_IMAGE_SIZE:
                with open(path, "wb") as f:
                    f.write(content)
                return name
            else:
                logger.debug(f"  ⚠️ 文件太小 ({len(content)}B): {url[:60]}...")
        elif resp.status_code == 404:
            logger.debug(f"  404: {url[:60]}...")
        else:
            logger.debug(f"  HTTP {resp.status_code}: {url[:60]}...")
    except requests.Timeout:
        logger.debug(f"  ⏰ 超时: {url[:60]}...")
    except Exception as e:
        logger.debug(f"  ❌ {e}: {url[:60]}...")

    return None


def download_batch(
    urls: List[str],
    cookie_str: str,
    dest_dir: Path = None,
    max_workers: int = None,
    desc: str = ""
) -> List[str]:
    """
    并发下载一批图片/视频。

    Args:
        urls: 图片 URL 列表
        cookie_str: Cookie 字符串
        dest_dir: 目标目录，默认 config.IMAGES_DIR
        max_workers: 并发线程数，默认 config.DOWNLOAD_WORKERS
        desc: 日志描述

    Returns:
        成功下载的本地文件名列表
    """
    if not urls:
        return []

    if dest_dir is None:
        dest_dir = config.IMAGES_DIR
    if max_workers is None:
        max_workers = config.DOWNLOAD_WORKERS

    dest_dir.mkdir(parents=True, exist_ok=True)

    # 去重
    unique_urls = list(dict.fromkeys(urls))
    total = len(unique_urls)

    if desc:
        logger.info(f"  📥 {desc}: {total} 个文件，{max_workers} 线程并行下载...")

    results = []
    failed = 0

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_map = {
            executor.submit(_download_single, url, cookie_str, dest_dir): url
            for url in unique_urls
        }
        for future in as_completed(future_map):
            try:
                result = future.result()
                if result:
                    results.append(result)
                else:
                    failed += 1
            except Exception:
                failed += 1

    if desc and total > 0:
        logger.info(f"  ✅ {desc}: 成功 {len(results)}/{total}, 失败 {failed}")

    return results
