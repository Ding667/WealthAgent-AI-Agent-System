"""企业级 AI 安全模块。

Phase 10-23 v2:
    - input_filter.py:   输入检测 (prompt injection / jailbreak / 越权请求)
    - output_filter.py:  输出检测 (金融违规 / 虚假收益 / 敏感信息泄露)
    - prompt_guard.py:   安全编排 + SecurityLog 审计

Phase 10-28:
    - rate_limiter.py:   API 滑动窗口限流
    - rbac.py:           基于角色的权限控制

集成流程:
    Input → Security Check → Agent → Output Check
              ↑                           ↑
         Rate Limit                   RBAC (admin APIs)
"""

from app.security.input_filter import InputFilter
from app.security.output_filter import OutputFilter
from app.security.prompt_guard import PromptGuard
from app.security.rate_limiter import RateLimiter, rate_limiter, rate_limit
from app.security.rbac import require_permission, require_admin, require_any_permission

__all__ = [
    "InputFilter",
    "OutputFilter",
    "PromptGuard",
    "RateLimiter",
    "rate_limiter",
    "rate_limit",
    "require_permission",
    "require_admin",
    "require_any_permission",
]
