"""RBAC 权限控制：基于角色的 API 访问控制。

Phase 10-28 新增:
    - require_permission(perm_code)  — FastAPI 依赖，检查用户是否拥有指定权限
    - require_admin()                — FastAPI 依赖，仅管理员可访问
    - get_user_permissions(user_id)  — 查询用户的所有权限代码

基于已有模型:
    User → UserRole → Role → RolePermission → Permission

用法:
    from app.security.rbac import require_permission, require_admin

    @router.get("/admin/sensitive")
    def admin_api(
        current_user: User = Depends(get_current_user),
        _perm: None = Depends(require_permission("admin.access")),
    ):
        ...

    @router.delete("/admin/users/{user_id}")
    def delete_user(
        current_user: User = Depends(get_current_user),
        _admin: None = Depends(require_admin()),
    ):
        ...
"""

import threading
import time
from typing import Optional

from fastapi import Depends, HTTPException, Request
from starlette.status import HTTP_403_FORBIDDEN

from app.db.database import SessionLocal
from app.db.models import User, UserRole, Role, RolePermission, Permission
from app.core.logger import get_logger
from app.core.security import get_current_user

logger = get_logger(__name__)

# 权限缓存（TTL 60 秒，减少 DB 查询）
_permission_cache: dict[int, tuple[float, set[str]]] = {}
_cache_lock = threading.Lock()
_CACHE_TTL = 60  # 秒


# ============================================================
# 权限查询
# ============================================================

def get_user_permissions(user_id: int) -> set[str]:
    """查询用户拥有的所有权限代码。

    结果缓存 60 秒以减少 DB 查询频率。

    Args:
        user_id: 用户 ID

    Returns:
        权限代码集合，如 {"agent.chat", "agent.tool", "admin.access"}
    """
    # 检查缓存
    now = time.monotonic()
    with _cache_lock:
        if user_id in _permission_cache:
            cached_at, perms = _permission_cache[user_id]
            if now - cached_at < _CACHE_TTL:
                return perms

    # 查 DB
    db = SessionLocal()
    try:
        perms: set[str] = set()

        # 查询用户角色 ID 列表
        role_ids = [
            row[0] for row in
            db.query(UserRole.role_id)
            .filter(UserRole.user_id == user_id)
            .all()
        ]

        if role_ids:
            # 查询角色对应的权限
            perm_codes = (
                db.query(Permission.code)
                .join(RolePermission, RolePermission.permission_id == Permission.id)
                .filter(RolePermission.role_id.in_(role_ids))
                .all()
            )
            perms = {row[0] for row in perm_codes}

        # 更新缓存
        with _cache_lock:
            _permission_cache[user_id] = (now, perms)

        logger.debug("[rbac] user_id=%d permissions=%s", user_id, perms)
        return perms

    except Exception as e:
        logger.error("[rbac] failed to get permissions for user_id=%d: %s", user_id, e)
        return set()
    finally:
        db.close()


def user_has_permission(user_id: int, permission_code: str) -> bool:
    """检查用户是否拥有指定权限。

    Args:
        user_id:         用户 ID
        permission_code: 权限代码，如 "admin.access"

    Returns:
        True 如果拥有该权限
    """
    perms = get_user_permissions(user_id)
    return permission_code in perms


def is_admin(user_id: int) -> bool:
    """检查用户是否是管理员。

    管理员判定：拥有 "admin.access" 或 "admin.*" 权限。
    """
    perms = get_user_permissions(user_id)
    return "admin.access" in perms or "admin.*" in perms


def invalidate_permission_cache(user_id: int) -> None:
    """使指定用户的权限缓存失效（角色变更后调用）。"""
    with _cache_lock:
        _permission_cache.pop(user_id, None)
        logger.info("[rbac] invalidated cache for user_id=%d", user_id)


# ============================================================
# FastAPI 依赖工厂
# ============================================================

def require_permission(permission_code: str):
    """创建 FastAPI 权限检查依赖。

    用法:
        @router.get("/admin/data")
        def admin_data(
            current_user: User = Depends(get_current_user),
            _perm: None = Depends(require_permission("admin.access")),
        ):
            ...

    Args:
        permission_code: 所需的权限代码
    """

    def _check_permission(
        current_user: User = Depends(get_current_user),
    ) -> None:
        if not user_has_permission(current_user.id, permission_code):
            logger.warning(
                "[rbac] permission denied: user_id=%d username=%s required=%s",
                current_user.id, current_user.username, permission_code,
            )
            raise HTTPException(
                status_code=HTTP_403_FORBIDDEN,
                detail={
                    "error": "permission_denied",
                    "message": f"需要权限: {permission_code}",
                    "required_permission": permission_code,
                },
            )

    return _check_permission


def require_admin():
    """创建 FastAPI 管理员权限检查依赖。

    用法:
        @router.delete("/admin/users/{id}")
        def delete_user(
            current_user: User = Depends(get_current_user),
            _admin: None = Depends(require_admin()),
        ):
            ...
    """

    def _check_admin(
        current_user: User = Depends(get_current_user),
    ) -> None:
        if not is_admin(current_user.id):
            logger.warning(
                "[rbac] admin access denied: user_id=%d username=%s",
                current_user.id, current_user.username,
            )
            raise HTTPException(
                status_code=HTTP_403_FORBIDDEN,
                detail={
                    "error": "admin_required",
                    "message": "需要管理员权限",
                },
            )

    return _check_admin


def require_any_permission(*permission_codes: str):
    """创建 FastAPI 权限检查依赖（任一权限即可）。

    用法:
        @router.get("/advanced")
        def advanced(
            current_user: User = Depends(get_current_user),
            _perm: None = Depends(require_any_permission("premium.access", "admin.access")),
        ):
            ...
    """

    def _check_any(
        current_user: User = Depends(_get_user_from_request),
    ) -> None:
        perms = get_user_permissions(current_user.id)
        if not any(p in perms for p in permission_codes):
            logger.warning(
                "[rbac] permission denied: user_id=%d required_any=%s",
                current_user.id, permission_codes,
            )
            raise HTTPException(
                status_code=HTTP_403_FORBIDDEN,
                detail={
                    "error": "permission_denied",
                    "message": f"需要以下任一权限: {', '.join(permission_codes)}",
                },
            )

    return _check_any


# ============================================================
# 内部依赖：从 Request 中获取当前用户
# ============================================================

def _get_user_from_request(request: Request) -> User:
    """从 request.state 获取当前用户。

    前提: 需先经过 get_current_user（或等效）设置 request.state.current_user。
    这是 FastAPI 子依赖的标准模式：require_permission 必须在 get_current_user 之后声明。
    """
    user = getattr(request.state, "current_user", None)
    if user is not None:
        return user

    raise HTTPException(
        status_code=HTTP_403_FORBIDDEN,
        detail="authentication required",
    )
