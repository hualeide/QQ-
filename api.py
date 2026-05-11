"""
API 客户端 —— 健壮的 QQ 空间 API 交互层
- 多端点自动 failover
- 指数退避 + 随机抖动限流
- 响应结构校验
- g_tk 签名全量匹配
"""
import re
import json
import time
import random
import hashlib
import logging
from typing import Optional, Dict, Any, List

import requests

try:
    from . import config
except ImportError:
    import config

logger = logging.getLogger("qzone.api")


def compute_g_tk(cookie_str: str) -> int:
    """
    从 Cookie 计算 g_tk 签名。
    全量匹配所有 p_skey/skey，取最新（最后一个），
    避免只拿第一个导致的签名错误。
    """
    candidates = []
    for key in ["p_skey", "skey"]:
        for m in re.finditer(rf"{key}=([^;]+)", cookie_str):
            candidates.append((key, m.group(1)))

    if not candidates:
        raise Exception("❌ Cookie 缺少 p_skey/skey，请重新登录 QQ 空间")

    # 取最后一个（最新）
    _, skey = candidates[-1]
    h = 5381
    for c in skey:
        h = (h << 5) + h + ord(c)
    return h & 0x7FFFFFFF


def _build_headers(cookie_str: str) -> Dict[str, str]:
    """构建通用请求头"""
    return {
        "User-Agent": config.USER_AGENT,
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Accept-Encoding": "gzip, deflate, br",
        "Referer": "https://user.qzone.qq.com/",
        "Cookie": cookie_str,
    }


def _backoff_delay(attempt: int) -> float:
    """指数退避 + 随机抖动"""
    delay = min(
        config.MAX_BACKOFF,
        config.BASE_BACKOFF * (config.BACKOFF_MULTIPLIER ** attempt)
    )
    jitter = random.uniform(*config.JITTER_RANGE)
    return delay + jitter


def _parse_response(text: str) -> Dict[str, Any]:
    """
    解析 QQ 空间 API 响应。
    处理 JSONP 包装、嵌套 data、异常格式。
    """
    # 去除 JSONP 包装: _Callback(...)
    text = text.strip()
    for pattern in [
        r"^_Callback\s*\(\s*",
        r"^callback\s*\(\s*",
        r"^jsonp\d+\s*\(\s*",
        r"^try\s*\{\s*_Callback\s*\(\s*",
    ]:
        m = re.match(pattern, text)
        if m:
            text = text[m.end():]
            break
    text = re.sub(r"\)\s*;?\s*$", "", text)
    text = re.sub(r"\}\s*catch\s*\(.*$", "}", text)  # try-catch 包装

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # 尝试找第一个合法 JSON 对象
        brace_start = text.find("{")
        brace_end = text.rfind("}")
        if brace_start >= 0 and brace_end > brace_start:
            try:
                return json.loads(text[brace_start:brace_end + 1])
            except json.JSONDecodeError:
                pass
        raise


def _validate_response(data: Dict[str, Any], context: str = "") -> bool:
    """
    校验 API 响应结构，发现异常格式时记录警告。
    """
    if not isinstance(data, dict):
        logger.warning(f"[{context}] 响应类型异常: {type(data)}")
        return False

    code = data.get("code", data.get("ret", -1))
    if code == -10000:
        return False  # 限流，不是结构问题
    if code != 0 and code != "0":
        msg = data.get("message", data.get("msg", "unknown"))
        # 某些正常场景 code 非 0
        logger.debug(f"[{context}] code={code} msg={msg}")
    return True


def api_request(
    endpoints: List[str],
    params: Dict[str, Any],
    cookie_str: str,
    method: str = "GET",
    context: str = "",
    retries: int = None,
) -> Dict[str, Any]:
    """
    通用 API 请求，带以下能力：
    - 多端点自动 failover：一个挂了自动切下一个
    - 指数退避 + 随机抖动：避免触发风控
    - WAF 拦截自动等待后重试
    - 响应结构校验

    Args:
        endpoints: API 端点列表，按优先级排序
        params: 请求参数
        cookie_str: Cookie 字符串
        method: HTTP 方法
        context: 日志上下文标签
        retries: 最大重试次数，默认使用配置值
    """
    if retries is None:
        retries = config.MAX_RETRIES

    params = dict(params)
    params["g_tk"] = compute_g_tk(cookie_str)
    params["format"] = "json"
    params["inCharset"] = "utf-8"
    params["outCharset"] = "utf-8"

    headers = _build_headers(cookie_str)
    last_error = None

    for attempt in range(retries):
        # 端点轮换：每 3 次重试后切换到下一个端点
        ep_idx = (attempt // 3) % len(endpoints)
        url = endpoints[ep_idx]

        try:
            if method == "GET":
                resp = requests.get(url, params=params, headers=headers, timeout=config.REQUEST_TIMEOUT)
            else:
                resp = requests.post(url, data=params, headers=headers, timeout=config.REQUEST_TIMEOUT)

            # WAF 拦截
            if resp.status_code == 501 or resp.status_code == 403:
                waf_wait = config.WAF_WAIT + random.uniform(0, 15)
                logger.warning(f"[{context}] 🛡️ WAF 拦截 (HTTP {resp.status_code})，等待 {waf_wait:.0f}s...")
                time.sleep(waf_wait)
                continue

            # 非 200
            if resp.status_code != 200:
                logger.warning(f"[{context}] HTTP {resp.status_code}，重试中...")
                time.sleep(_backoff_delay(attempt))
                continue

            data = _parse_response(resp.text)
            _validate_response(data, context)

            code = data.get("code", data.get("ret", -1))

            # 限流
            if code == -10000 or code == -3000 or code == -4001:
                delay = _backoff_delay(attempt)
                logger.info(
                    f"[{context}] ⏳ 限流 (code={code})，等待 {delay:.1f}s "
                    f"(第 {attempt+1}/{retries} 次)..."
                )
                time.sleep(delay)
                continue

            # 需要登录
            if code == -3001 or code == -4005:
                raise Exception(f"❌ Cookie 已失效 (code={code})，请重新登录 QQ 空间")

            return data

        except requests.ConnectionError:
            logger.warning(f"[{context}] 🔗 端点不可达: {url[:60]}...，尝试切换...")
            last_error = f"ConnectionError: {url}"
            time.sleep(2)
            continue
        except requests.Timeout:
            logger.warning(f"[{context}] ⏰ 请求超时: {url[:60]}...")
            last_error = f"Timeout: {url}"
            time.sleep(2)
            continue
        except json.JSONDecodeError as e:
            logger.warning(f"[{context}] 📛 JSON 解析失败: {e}")
            last_error = str(e)
            time.sleep(3)
            continue
        except Exception as e:
            logger.error(f"[{context}] ❌ 未知错误: {e}")
            last_error = str(e)
            time.sleep(_backoff_delay(attempt))
            continue

    # 全部重试耗尽
    raise Exception(
        f"❌ API 请求失败（{retries}次重试用尽，{len(endpoints)}个端点尝试）\n"
        f"   最后错误: {last_error}\n"
        f"   建议：检查网络、重新获取 Cookie、或等待片刻后重试"
    )
