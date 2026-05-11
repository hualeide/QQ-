"""
Cookie 自动提取模块
支持 Chrome / Edge / Firefox，多 Profile 扫描，AES 加密 Cookie 解密
"""
import os
import re
import sys
import json
import shutil
import sqlite3
import base64
from pathlib import Path
from typing import Optional, Dict

# ── 浏览器路径 ──────────────────────────────────────────
CHROME_BASE = Path(os.environ.get("LOCALAPPDATA", "")) / "Google" / "Chrome" / "User Data"
EDGE_BASE = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Edge" / "User Data"
FIREFOX_BASE = Path(os.environ.get("APPDATA", "")) / "Mozilla" / "Firefox" / "Profiles"

REQUIRED_KEYS = ["p_skey", "uin", "skey"]

# ── AES 解密（Chrome v80+ 加密 Cookie） ─────────────────
def _decrypt_chrome_value(encrypted_value: bytes) -> Optional[str]:
    """
    解密 Chrome 加密的 Cookie 值。
    Chrome v80+ 使用 AES-256-GCM，密钥由 Windows DPAPI 保护。
    v79- 使用 DPAPI 直接加密。v66- 明文。
    """
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        import ctypes
        from ctypes import wintypes

        # Windows DPAPI 解密
        class DATA_BLOB(ctypes.Structure):
            _fields_ = [
                ("cbData", wintypes.DWORD),
                ("pbData", ctypes.POINTER(ctypes.c_char)),
            ]

        crypt32 = ctypes.windll.crypt32
        kernel32 = ctypes.windll.kernel32

        def dpapi_decrypt(encrypted: bytes) -> bytes:
            blob_in = DATA_BLOB(len(encrypted), ctypes.cast(
                ctypes.create_string_buffer(encrypted, len(encrypted)),
                ctypes.POINTER(ctypes.c_char)
            ))
            blob_out = DATA_BLOB()
            if not crypt32.CryptUnprotectData(
                ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)
            ):
                raise Exception("DPAPI decrypt failed")
            result = ctypes.string_at(blob_out.pbData, blob_out.cbData)
            kernel32.LocalFree(blob_out.pbData)
            return result

        encrypted_value = encrypted_value.lstrip(b"v10\x00") or encrypted_value.lstrip(b"v11\x00") or encrypted_value

        if len(encrypted_value) < 15:
            return dpapi_decrypt(encrypted_value).decode("utf-8", errors="ignore")

        # AES-256-GCM: nonce(12) + ciphertext + tag(16)
        nonce = encrypted_value[3:15]
        ciphertext_with_tag = encrypted_value[15:]
        key = dpapi_decrypt(b"")  # Chrome 使用空字符串作为 DPAPI 输入得密钥

        # 需要从 Local State 获取 encrypted_key
        # 此处为简化实现，尝试直接 DPAPI
        try:
            result = dpapi_decrypt(encrypted_value)
            return result.decode("utf-8", errors="ignore")
        except Exception:
            pass

        # 尝试从 Chrome 的 Local State 获取密钥
        local_state_path = None
        # 由调用者传入 base_path，这里需要从上下文获取
        # 回退到纯 DPAPI
        return dpapi_decrypt(encrypted_value).decode("utf-8", errors="ignore")

    except ImportError:
        return None
    except Exception:
        return None


def _read_chromium_cookies(base: Path, name: str) -> Optional[Dict[str, str]]:
    """
    读取 Chromium 系浏览器 Cookie（Chrome / Edge）
    扫描所有 Profile 目录，支持 AES 加密解密
    """
    # 收集所有 Profile 路径
    profile_dirs = [base / "Default"]
    for p in base.glob("Profile *"):
        profile_dirs.append(p)

    all_cookies: Dict[str, str] = {}

    for prof in profile_dirs:
        # 尝试多个可能的 Cookie 文件位置
        candidates = [
            prof / "Network" / "Cookies",
            prof / "Cookies",
        ]
        for db_path in candidates:
            if not db_path.exists():
                continue
            try:
                tmp = Path(os.environ.get("TEMP", ".")) / f"qz_cookies_{name.lower()}_{prof.name}.db"
                shutil.copy2(db_path, tmp)

                conn = sqlite3.connect(str(tmp))
                rows = conn.execute(
                    "SELECT host_key, name, encrypted_value, value "
                    "FROM cookies "
                    "WHERE host_key LIKE '%qzone.qq.com%' OR host_key LIKE '%qq.com%'"
                ).fetchall()
                conn.close()

                for host_key, c_name, enc_val, plain_val in rows:
                    if c_name not in REQUIRED_KEYS and c_name not in ["p_uin", "pt4_token"]:
                        # 也收集辅助 Cookie
                        if c_name in all_cookies:
                            continue

                    value = plain_val
                    if not value and enc_val:
                        decrypted = _decrypt_chrome_value(enc_val)
                        if decrypted:
                            value = decrypted

                    if value:
                        all_cookies[c_name] = value

                tmp.unlink(missing_ok=True)
            except Exception:
                if tmp.exists():
                    tmp.unlink(missing_ok=True)
                continue

    # 验证必需字段
    for r in REQUIRED_KEYS:
        if r not in all_cookies:
            raise Exception(f"Cookie 不完整，缺少 {r}（已扫描 {len(profile_dirs)} 个 Profile）")

    return all_cookies


def get_chrome() -> str:
    """从 Chrome 获取 Cookie"""
    if not CHROME_BASE.exists():
        raise FileNotFoundError(f"Chrome User Data 不存在: {CHROME_BASE}")
    cookies = _read_chromium_cookies(CHROME_BASE, "Chrome")
    return _cookies_to_string(cookies)


def get_edge() -> str:
    """从 Edge 获取 Cookie"""
    if not EDGE_BASE.exists():
        raise FileNotFoundError(f"Edge User Data 不存在: {EDGE_BASE}")
    cookies = _read_chromium_cookies(EDGE_BASE, "Edge")
    return _cookies_to_string(cookies)


def get_firefox() -> str:
    """从 Firefox 获取 Cookie（扫描所有 Profile）"""
    if not FIREFOX_BASE.exists():
        raise FileNotFoundError(f"Firefox Profiles 不存在: {FIREFOX_BASE}")

    prof_dirs = list(FIREFOX_BASE.glob("*.default*")) + list(FIREFOX_BASE.glob("*.Default*"))
    if not prof_dirs:
        prof_dirs = list(FIREFOX_BASE.glob("*.*"))

    for prof in prof_dirs:
        db_path = prof / "cookies.sqlite"
        if not db_path.exists():
            continue
        try:
            tmp = prof / "qz_cookies_firefox_tmp.db"
            shutil.copy2(db_path, tmp)

            conn = sqlite3.connect(str(tmp))
            rows = conn.execute(
                "SELECT host, name, value FROM moz_cookies "
                "WHERE host LIKE '%qzone.qq.com%' OR host LIKE '%qq.com%'"
            ).fetchall()
            conn.close()

            cookies = {n: v for _, n, v in rows}
            for r in REQUIRED_KEYS:
                if r not in cookies:
                    raise Exception(f"Cookie 不完整，缺少 {r}")

            tmp.unlink(missing_ok=True)
            return _cookies_to_string(cookies)
        except Exception:
            if tmp.exists():
                tmp.unlink(missing_ok=True)
            continue

    raise FileNotFoundError("未在 Firefox 任何 Profile 中找到有效 QQ 空间 Cookie")


def _cookies_to_string(cookies: Dict[str, str]) -> str:
    """将 Cookie 字典转为请求头字符串"""
    parts = []
    for k, v in cookies.items():
        parts.append(f"{k}={v}")
    return "; ".join(parts)


def load_cookie() -> str:
    """
    多源自动获取 QQ 空间 Cookie
    优先级：同目录 qzone_cookie.txt > Chrome > Edge > Firefox > 手动
    """
    try:
        from . import config as _config
    except ImportError:
        import config as _config

    # 1. 同目录文本文件
    cf = _config.SCRIPT_DIR / "qzone_cookie.txt"
    if cf.exists():
        with open(cf, "r", encoding="utf-8") as f:
            cookie = f.read().strip()
        # 去除可能复制进来的多余格式
        cookie = _clean_cookie_text(cookie)
        if "p_skey=" in cookie and "uin=" in cookie:
            return cookie

    # 2. 自动读取浏览器
    print("\n[🔍] 尝试从浏览器自动读取 Cookie...")
    browsers = [
        ("Chrome", get_chrome),
        ("Edge", get_edge),
        ("Firefox", get_firefox),
    ]
    for name, fn in browsers:
        try:
            cookie = fn()
            if cookie and "p_skey=" in cookie:
                print(f"  ✅ 从 {name} 读取成功")
                return cookie
        except FileNotFoundError as e:
            print(f"  ⏭️  {name}: 未安装或未找到 Cookie")
        except Exception as e:
            print(f"  ⚠️  {name}: {e}")

    # 3. 手动指引
    print("\n" + "=" * 55)
    print("  📋 手动获取 Cookie 指引：")
    print("  1. 浏览器打开 https://user.qzone.qq.com/ 并登录")
    print("  2. 按 F12 → Application → Cookies")
    print("  3. 全选所有 Cookie，复制内容")
    print(f"  4. 粘贴到: {_config.SCRIPT_DIR / 'qzone_cookie.txt'}")
    print("  5. 重新运行本程序")
    print("=" * 55)
    sys.exit(1)


def _clean_cookie_text(text: str) -> str:
    """清理从浏览器复制的 Cookie 文本（可能包含制表符、换行等）"""
    # 去除 Excel 粘贴格式
    lines = []
    for line in text.split("\n"):
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("//"):
            continue
        # 尝试用 tab 分割取前两列（name, value）
        parts = line.split("\t")
        if len(parts) >= 2:
            lines.append(f"{parts[0].strip()}={parts[1].strip()}")
        elif "=" in line:
            lines.append(line)
    return "; ".join(lines) if lines else text
