"""Rate Limiter：滑动窗口限流器。

Phase 10-28 新增:
    - 基于内存的滑动窗口限流（单节点）
    - 可选 Redis 后端（多节点）
    - FastAPI 依赖注入接口

策略:
    - 按用户 ID 限流（精确）
    - 按 IP 限流（兜底，未认证用户）
    - 全局限流（保护服务）

用法:
    from app.security.rate_limiter import RateLimiter, rate_limit

    @router.post("/chat")
    def chat(
        current_user: User = Depends(get_current_user),
        _rate: None = Depends(rate_limit("chat", per_minute=10)),
    ):
        ...
"""

import time
import threading
from collections import defaultdict
from typing import Optional

from fastapi import Request, HTTPException, Depends
from starlette.status import HTTP_429_TOO_MANY_REQUESTS

from app.core.config import settings
from app.core.logger import get_logger

logger = get_logger(__name__)


# ============================================================
# In-Memory Sliding Window
# ============================================================

class SlidingWindow:
    """线程安全的滑动窗口计数器。

    每个窗口独立追踪其请求时间戳列表，
    过期时间戳自动清理。
    """

    def __init__(self, max_requests: int, window_seconds: int):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._windows: dict[str, list[float]] = defaultdict(list)
        self._lock = threading.Lock()

    def is_allowed(self, key: str) -> tuple[bool, int, int]:
        """检查 key 是否允许通过。

        Args:
            key: 限流键（如 user_id 或 IP）

        Returns:
            (allowed, remaining, reset_seconds)
        """
        now = time.monotonic()
        cutoff = now - self.window_seconds

        with self._lock:
            timestamps = self._windows[key]

            # 清理过期时间戳
            while timestamps and timestamps[0] < cutoff:
                timestamps.pop(0)

            current_count = len(timestamps)
            if current_count >= self.max_requests:
                # 计算重置时间
                reset_seconds = int(timestamps[0] - cutoff) if timestamps else self.window_seconds
                return False, 0, max(reset_seconds, 1)

            timestamps.append(now)
            remaining = self.max_requests - len(timestamps)
            return True, remaining, self.window_seconds

    def get_status(self, key: str) -> dict:
        """查询 key 的限流状态（不消耗配额）。"""
        now = time.monotonic()
        cutoff = now - self.window_seconds

        with self._lock:
            timestamps = self._windows.get(key, [])
            while timestamps and timestamps[0] < cutoff:
                timestamps.pop(0)
            current = len(timestamps)
            return {
                "key": key,
                "current": current,
                "limit": self.max_requests,
                "remaining": max(0, self.max_requests - current),
                "window_seconds": self.window_seconds,
            }

    def reset(self, key: str) -> None:
        """重置指定 key 的窗口。"""
        with self._lock:
            self._windows.pop(key, None)

    def cleanup(self) -> int:
        """清理所有过期窗口，返回清理数量。"""
        now = time.monotonic()
        removed = 0
        with self._lock:
            stale = []
            for key, timestamps in self._windows.items():
                while timestamps and timestamps[0] < now - self.window_seconds:
                    timestamps.pop(0)
                if not timestamps:
                    stale.append(key)
            for key in stale:
                del self._windows[key]
                removed += 1
        return removed


# ============================================================
# Rate Limiter Manager
# ============================================================

class RateLimiter:
    """限流管理器：管理多个滑动窗口策略。

    单例模式，全局唯一。
    """

    _instance: Optional["RateLimiter"] = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        self._limiters: dict[str, SlidingWindow] = {}
        self._enabled = settings.RATE_LIMIT_ENABLED
        logger.info("[ratelimit] backend=%s enabled=%s",
                     settings.RATE_LIMIT_BACKEND, self._enabled)

    def _get_limiter(self, name: str, max_requests: int, window_seconds: int) -> SlidingWindow:
        """获取或创建限流窗口。"""
        key = f"{name}:{max_requests}:{window_seconds}"
        if key not in self._limiters:
            self._limiters[key] = SlidingWindow(max_requests, window_seconds)
            logger.info("[ratelimit] created limiter: name=%s max=%d window=%ds",
                         name, max_requests, window_seconds)
        return self._limiters[key]

    def check(self, name: str, key: str,
              max_requests: int, window_seconds: int) -> tuple[bool, int, int]:
        """检查是否允许通过。

        Args:
            name:           策略名称（如 "chat"）
            key:            限流键（如 user_id "user:42"）
            max_requests:   窗口内最大请求数
            window_seconds: 窗口时长（秒）

        Returns:
            (allowed, remaining, reset_seconds)
        """
        if not self._enabled:
            return True, max_requests, window_seconds

        limiter = self._get_limiter(name, max_requests, window_seconds)
        return limiter.is_allowed(key)

    def get_status(self, name: str, max_requests: int, window_seconds: int,
                   key: str) -> dict:
        """查询限流状态。"""
        limiter = self._get_limiter(name, max_requests, window_seconds)
        return limiter.get_status(key)

    def reset(self, name: str, max_requests: int, window_seconds: int,
              key: str = "") -> None:
        """重置限流窗口。key="" 重置该策略所有窗口。"""
        limiter = self._get_limiter(name, max_requests, window_seconds)
        if key:
            limiter.reset(key)
        else:
            limiter.cleanup()

    # ---- FastAPI 依赖工厂 ----

    def dependency(self, name: str, per_minute: int = 60,
                   per_hour: int = 0,
                   key_func=None):
        """创建 FastAPI Depends 限流依赖。

        Args:
            name:       策略名称
            per_minute: 每分钟上限
            per_hour:   每小时上限（0=不限）
            key_func:   自定义键提取函数 (request, user) -> str

        Returns:
            FastAPI 依赖函数
        """
        rate_limiter = self

        def _rate_limit(
            request: Request,
        ) -> None:
            # 提取用户 ID（安全获取，避免触发 auth）
            user_id = None
            try:
                if hasattr(request.state, "user_id"):
                    user_id = request.state.user_id
            except Exception:
                pass

            # 构建限流键
            if key_func:
                limit_key = key_func(request)
            elif user_id:
                limit_key = f"user:{user_id}"
            else:
                limit_key = f"ip:{request.client.host if request.client else 'unknown'}"

            # 每分钟限流
            if per_minute > 0:
                allowed, remaining, reset = rate_limiter.check(
                    name, limit_key, per_minute, 60,
                )
                if not allowed:
                    logger.warning(
                        "[ratelimit] BLOCKED name=%s key=%s per_minute=%d",
                        name, limit_key, per_minute,
                    )
                    raise HTTPException(
                        status_code=HTTP_429_TOO_MANY_REQUESTS,
                        detail={
                            "error": "rate_limit_exceeded",
                            "message": f"请求过于频繁，请 {reset} 秒后重试",
                            "limit": f"{per_minute}/minute",
                            "remaining": 0,
                            "reset_seconds": reset,
                        },
                    )

            # 每小时限流
            if per_hour > 0:
                allowed, remaining, reset = rate_limiter.check(
                    f"{name}_hourly", limit_key, per_hour, 3600,
                )
                if not allowed:
                    logger.warning(
                        "[ratelimit] BLOCKED name=%s key=%s per_hour=%d",
                        name, limit_key, per_hour,
                    )
                    raise HTTPException(
                        status_code=HTTP_429_TOO_MANY_REQUESTS,
                        detail={
                            "error": "rate_limit_exceeded",
                            "message": f"小时请求次数已达上限，请 {reset} 秒后重试",
                            "limit": f"{per_hour}/hour",
                            "remaining": 0,
                            "reset_seconds": reset,
                        },
                    )

        return _rate_limit


# 全局单例
rate_limiter = RateLimiter()


# ============================================================
# 快捷限流依赖工厂
# ============================================================

def rate_limit(
    name: str,
    per_minute: int | None = None,
    per_hour: int | None = None,
) -> callable:
    """创建限流 FastAPI 依赖。

    当 per_minute/per_hour 为 None 时，自动从 settings 读取对应策略的默认值：
        - "chat"   → RATE_LIMIT_CHAT_PER_MINUTE / RATE_LIMIT_CHAT_PER_HOUR
        - "auth"   → RATE_LIMIT_AUTH_PER_MINUTE
        - "upload" → RATE_LIMIT_UPLOAD_PER_MINUTE
        - 其他     → 60/分钟

    用法:
        @router.post("/chat")
        def chat(
            current_user: User = Depends(get_current_user),
            _rl: None = Depends(rate_limit("chat")),
        ):
            ...
    """
    # 从配置读取默认值
    if per_minute is None:
        policy_map = {
            "chat": settings.RATE_LIMIT_CHAT_PER_MINUTE,
            "auth": settings.RATE_LIMIT_AUTH_PER_MINUTE,
            "upload": settings.RATE_LIMIT_UPLOAD_PER_MINUTE,
        }
        per_minute = policy_map.get(name, 60)

    if per_hour is None:
        if name == "chat":
            per_hour = settings.RATE_LIMIT_CHAT_PER_HOUR
        else:
            per_hour = 0

    return rate_limiter.dependency(
        name=name,
        per_minute=per_minute,
        per_hour=per_hour,
    )


def rate_limit_by_user(
    name: str,
    per_minute: int = 60,
    per_hour: int = 0,
) -> callable:
    """按用户 ID 限流（需先经过 get_current_user）。

    用法:
        @router.post("/chat")
        def chat(
            current_user: User = Depends(get_current_user),
            _rl: None = Depends(rate_limit_by_user("chat", per_minute=10)),
        ):
            ...
    """
    def key_func(request: Request) -> str:
        # request.state.user_id 由中间件提前写入
        uid = getattr(request.state, "user_id", None)
        return f"user:{uid}" if uid else f"ip:{request.client.host}"

    return rate_limiter.dependency(
        name=name,
        per_minute=per_minute,
        per_hour=per_hour,
        key_func=key_func,
    )


def rate_limit_global(per_minute: int) -> callable:
    """全局限流（所有请求共享配额）。

    用于保护服务不被完全打垮。
    """
    return rate_limiter.dependency(
        name="global",
        per_minute=per_minute,
        key_func=lambda _: "global",
    )
