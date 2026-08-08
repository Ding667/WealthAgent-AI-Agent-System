"""认证接口：注册 + 登录，返回 JWT token。

Phase 10-28: 增加限流（防暴力破解）。
"""
from fastapi import APIRouter, Depends, Request

from app.db.database import SessionLocal
from app.db.models import User
from app.core.security import hash_password, verify_password, create_token
from app.core.exceptions import BusinessException
from app.core.logger import get_logger
from app.schemas.auth import RegisterOut, LoginOut, UserBrief, AuthRequest
from app.schemas.response import ApiResponse
from app.security.rate_limiter import rate_limit

logger = get_logger(__name__)
router = APIRouter()


@router.post("/auth/register", response_model=ApiResponse[RegisterOut])
def register(
    body: AuthRequest,
    request: Request,
    _rl: None = Depends(rate_limit("auth", per_minute=None)),  # 使用全局配置
):
    """用户注册：创建账户，密码 bcrypt 哈希存储。

    示例: POST /api/auth/register  Body: {"username":"zhangsan","password":"123456"}
    """
    username = body.username
    password = body.password
    db = SessionLocal()
    try:
        existing = db.query(User).filter(User.username == username).first()
        if existing:
            logger.warning("[auth] register failed: username=%s already exists", username)
            raise BusinessException(code=40901, message="username already exists", status_code=409)

        user = User(
            username=username,
            password_hash=hash_password(password),
        )
        db.add(user)
        db.commit()
        db.refresh(user)

        logger.info("[auth] user registered: id=%d username=%s", user.id, username)
        return ApiResponse(
            code=200,
            message="ok",
            data=RegisterOut(
                message="user registered",
                id=user.id,
                username=user.username,
            ),
        )
    finally:
        db.close()


@router.post("/auth/login", response_model=ApiResponse[LoginOut])
def login(
    body: AuthRequest,
    request: Request,
    _rl: None = Depends(rate_limit("auth", per_minute=None)),
):
    """用户登录：验证密码，返回 JWT token。

    示例: POST /api/auth/login  Body: {"username":"zhangsan","password":"123456"}

    返回 token 后，前端在每个请求携带 header:
        Authorization: Bearer <token>
    """
    username = body.username
    password = body.password
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.username == username).first()
        if user is None:
            logger.warning("[auth] login failed: username=%s not found", username)
            raise BusinessException(code=40101, message="invalid username or password", status_code=401)

        if not user.password_hash or not verify_password(password, user.password_hash):
            logger.warning("[auth] login failed: username=%s bad password", username)
            raise BusinessException(code=40101, message="invalid username or password", status_code=401)

        token = create_token(user.id, user.username)
        logger.info("[auth] login success: id=%d username=%s", user.id, username)
        return ApiResponse(
            code=200,
            message="ok",
            data=LoginOut(
                message="login success",
                token=token,
                user=UserBrief(id=user.id, username=user.username),
            ),
        )
    finally:
        db.close()
