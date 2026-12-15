# -*- coding: utf-8 -*-
"""多用户鉴权与密码学核心模块（零第三方扩展依赖）：
1. 支持邮箱或手机号归一化校验（大陆 11 位手机号自动统一 +86 前缀，邮箱统一小写）。
2. PBKDF2-HMAC-SHA256（310,000 轮迭代 + 16 字节随机盐）存储密码 + 常量时间比对。
3. HMAC-SHA256 签名会话令牌（含 uid / ver / exp），支持修改密码或全局登出时按 token_version 即时失效。
4. 滑动窗口登录防暴力破解限流（按 IP + 账号桶）。
5. 可配置兼容旧版 DEMO_PASSWORD（单元测试默认保留兼容，生产环境可置 ALLOW_DEMO_PASSWORD_AUTH=false 关闭）。
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import threading
import time
from dataclasses import dataclass
from datetime import datetime

from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.models.user import User

_EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,24}$")
_CN_PHONE_RE = re.compile(r"^1[3-9]\d{9}$")
_INTL_PHONE_RE = re.compile(r"^\+[1-9]\d{6,14}$")

_PBKDF2_ITERATIONS = 310_000


@dataclass(frozen=True)
class CurrentUser:
    """请求级已认证主体。id=None 仅代表旧版 DEMO_PASSWORD 兼容会话。"""

    id: int | None
    email: str | None
    phone: str | None
    display_name: str
    role: str = "user"
    is_demo: bool = False

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def masked_account(self) -> str:
        if self.phone:
            if len(self.phone) == 11:
                return f"{self.phone[:3]}****{self.phone[-4:]}"
            return f"{self.phone[:3]}***{self.phone[-3:]}"
        if self.email:
            local, _, domain = self.email.partition("@")
            if len(local) <= 2:
                return f"{local[:1]}***@{domain}"
            return f"{local[:2]}***@{domain}"
        return self.display_name


def parse_account(raw_account: str) -> tuple[str, str]:
    """识别并归一化账号，返回 ('email' | 'phone', normalized_value)；格式不合法抛 ValueError。"""
    text = (raw_account or "").strip()
    if not text:
        raise ValueError("请输入邮箱或手机号")

    if "@" in text:
        normalized_email = text.lower()
        if len(normalized_email) > 191 or not _EMAIL_RE.match(normalized_email):
            raise ValueError("邮箱格式不正确，请检查后重试")
        return "email", normalized_email

    # 去除手机号中常见的空格、短横线、括号
    cleaned = re.sub(r"[\s\-()]", "", text)
    if cleaned.startswith("+86"):
        cleaned = cleaned[3:]
    elif cleaned.startswith("0086"):
        cleaned = cleaned[4:]
    elif len(cleaned) == 13 and cleaned.startswith("861"):
        cleaned = cleaned[2:]

    if _CN_PHONE_RE.match(cleaned):
        return "phone", cleaned
    if _INTL_PHONE_RE.match(cleaned):
        return "phone", cleaned
    raise ValueError("手机号或邮箱格式不正确（支持中国大陆 11 位手机号、国际 +区号手机号或标准邮箱）")


def default_display_name(kind: str, value: str) -> str:
    if kind == "phone":
        if len(value) == 11:
            return f"用户{value[-4:]}"
        return f"用户{value[-4:]}"
    local = value.split("@", 1)[0]
    return local[:32] or "新用户"


def hash_password(password: str) -> str:
    if not password or len(password) < 6:
        raise ValueError("密码长度至少为 6 位")
    if len(password) > 128:
        raise ValueError("密码长度不能超过 128 位")
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt),
        _PBKDF2_ITERATIONS,
    )
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, iter_str, salt, expected_hex = stored_hash.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        dk = hashlib.pbkdf2_hmac(
            "sha256",
            (password or "").encode("utf-8"),
            bytes.fromhex(salt),
            iterations,
        )
        return hmac.compare_digest(dk.hex(), expected_hex)
    except Exception:
        return False


def _signing_secret() -> bytes:
    raw = (getattr(settings, "AUTH_SECRET_KEY", "") or "").strip()
    if raw:
        return raw.encode("utf-8")
    # 未显式配置 AUTH_SECRET_KEY 时，基于服务端本地数据库密码派生确定性签名密钥，确保进程重启后令牌不丢失
    seed = f"llmops-auth-v1|{settings.MYSQL_PASSWORD}|{settings.DEMO_PASSWORD}|{settings.MYSQL_DATABASE}"
    return hashlib.sha256(seed.encode("utf-8")).digest()


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode((text + pad).encode("ascii"))


def create_access_token(user_id: int, token_version: int = 1, ttl_seconds: int | None = None) -> tuple[str, int]:
    ttl = ttl_seconds if ttl_seconds is not None else int(settings.AUTH_TOKEN_TTL_HOURS * 3600)
    now = int(time.time())
    payload = {
        "uid": int(user_id),
        "ver": int(token_version),
        "iat": now,
        "exp": now + ttl,
    }
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(_signing_secret(), f"u1.{payload_b64}".encode("ascii"), hashlib.sha256).digest()
    sig_b64 = _b64url_encode(sig)
    return f"u1.{payload_b64}.{sig_b64}", ttl


def decode_access_token(token: str) -> dict | None:
    parts = (token or "").split(".")
    if len(parts) != 3 or parts[0] != "u1":
        return None
    _, payload_b64, sig_b64 = parts
    expected_sig = hmac.new(_signing_secret(), f"u1.{payload_b64}".encode("ascii"), hashlib.sha256).digest()
    try:
        actual_sig = _b64url_decode(sig_b64)
    except Exception:
        return None
    if not hmac.compare_digest(actual_sig, expected_sig):
        return None
    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception:
        return None
    if not isinstance(payload, dict):
        return None
    exp = payload.get("exp")
    uid = payload.get("uid")
    if not isinstance(exp, int) or not isinstance(uid, int):
        return None
    if exp < int(time.time()):
        return None
    return payload


class _LoginRateLimiter:
    """轻量内存滑动窗口限流器：防止公网登录/注册接口被暴力撞库。"""

    def __init__(self, max_attempts: int = 10, window_seconds: int = 300) -> None:
        self._max = max_attempts
        self._window = window_seconds
        self._lock = threading.Lock()
        self._buckets: dict[str, list[float]] = {}

    def check(self, key: str) -> None:
        now = time.monotonic()
        cutoff = now - self._window
        with self._lock:
            hits = [ts for ts in self._buckets.get(key, []) if ts > cutoff]
            if len(hits) >= self._max:
                raise HTTPException(
                    status_code=429,
                    detail="登录尝试过于频繁，请 5 分钟后再试",
                )
            self._buckets[key] = hits

    def record_failure(self, key: str) -> None:
        now = time.monotonic()
        cutoff = now - self._window
        with self._lock:
            hits = [ts for ts in self._buckets.get(key, []) if ts > cutoff]
            hits.append(now)
            self._buckets[key] = hits

    def clear(self, key: str) -> None:
        with self._lock:
            self._buckets.pop(key, None)


login_limiter = _LoginRateLimiter()


def user_to_current(user: User) -> CurrentUser:
    return CurrentUser(
        id=user.id,
        email=user.email,
        phone=user.phone,
        display_name=user.display_name,
        role=user.role or "user",
        is_demo=False,
    )


def get_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> CurrentUser:
    """统一鉴权依赖：解析 Bearer 用户签名令牌（或兼容模式下的 DEMO_PASSWORD），返回 CurrentUser。"""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="未登录或登录凭证缺失，请先登录")

    raw_token = authorization[len("Bearer ") :].strip()
    if not raw_token:
        raise HTTPException(status_code=401, detail="未登录或登录凭证为空")

    # 1. 优先解析多用户签名令牌 u1.<payload>.<sig>
    payload = decode_access_token(raw_token)
    if payload is not None:
        user = db.query(User).filter(User.id == payload["uid"]).first()
        if user is None or not user.is_active:
            raise HTTPException(status_code=401, detail="账号不存在或已被停用，请重新登录")
        if int(payload.get("ver", 1)) != int(user.token_version or 1):
            raise HTTPException(status_code=401, detail="登录状态已失效，请重新登录")
        return user_to_current(user)

    # 2. 可选：兼容旧版 DEMO_PASSWORD（单元测试与离线评测脚本默认开启，公网环境可关闭）
    if (
        getattr(settings, "ALLOW_DEMO_PASSWORD_AUTH", True)
        and settings.DEMO_PASSWORD
        and hmac.compare_digest(raw_token, settings.DEMO_PASSWORD)
    ):
        return CurrentUser(
            id=None,
            email=None,
            phone=None,
            display_name="演示访客",
            role="admin",
            is_demo=True,
        )

    raise HTTPException(status_code=401, detail="登录已过期或凭证无效，请重新登录")


async def require_auth(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    """挂载在受保护 Router 上的统一鉴权入口。"""
    return user
