"""JWT 认证模块：密码哈希、Token 生成/解析、当前用户依赖注入。

Phase 10-28 增强:
    - get_current_user 写入 request.state.user_id 供限流器/RBAC 使用
    - get_current_admin_user 管理员身份验证依赖
"""
from datetime import datetime, timedelta, timezone

import bcrypt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

from app.core.config import settings
from app.db.database import SessionLocal
from app.db.models import User

# 由 get_current_user 统一生成认证错误，避免 FastAPI 在缺少 header 时
# 直接返回含糊的 403 "Not authenticated"。
bearer_scheme = HTTPBearer(auto_error=False)


# ===== 密码 =====

def hash_password(password: str) -> str:
    """使用 bcrypt 哈希密码。"""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    """验证明文密码与哈希是否匹配。"""
    return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))


# ===== JWT =====

def create_token(user_id: int, username: str) -> str:
    """生成 JWT access token。

    Args:
        user_id:  用户主键 id
        username: 用户名

    Returns:
        JWT 字符串
    """
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    payload = {
        "sub": str(user_id),
        "username": username,
        "exp": expire,
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def verify_token(token: str) -> dict | None:
    """解析并验证 JWT token。

    Returns:
        解析后的 payload dict，失败返回 None
    """
    try:
        payload = jwt.decode(
            token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM]
        )
        return payload
    except JWTError:
        return None


# ===== 依赖注入（FastAPI Depends） =====

def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> User:
    """从 Authorization header 中解析 JWT，返回当前 User 对象。

    Phase 10-28: 同时将 user_id 写入 request.state，供限流器/RBAC 使用。

    用法：
        @router.get("/xxx")
        def my_route(current_user: User = Depends(get_current_user)):
            ...

    前端请求时需携带 header：
        Authorization: Bearer <token>
    """
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials
    payload = verify_token(token)
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid or expired token",
        )

    try:
        user_id = int(payload.get("sub", 0))
    except (TypeError, ValueError):
        user_id = 0
    if user_id == 0:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid token payload",
        )

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="user not found",
            )

        # Phase 10-28: 注入 request.state 供后续中间件使用
        request.state.user_id = user.id
        request.state.current_user = user
        # Tool 权限等级统一由 RBAC 角色推导，供后续 Agent/路由复用。
        try:
            from app.services.auth_service import get_user_level
            request.state.user_level = get_user_level(user.id)
        except Exception:
            request.state.user_level = "basic"

        return user
    finally:
        db.close()


def get_current_admin_user(
    current_user: User = Depends(get_current_user),
) -> User:
    """验证当前用户是否为管理员。

    管理员判定: 拥有 "admin.access" 权限。
    用法：
        @router.delete("/admin/users/{id}")
        def delete_user(admin: User = Depends(get_current_admin_user)):
            ...
    """
    from app.security.rbac import is_admin

    if not is_admin(current_user.id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="admin access required",
        )
    return current_user
