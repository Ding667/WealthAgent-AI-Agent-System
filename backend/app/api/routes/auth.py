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
from app.services.auth_service import get_user_roles
from app.services.system_log_service import get_request_context, record_system_log

logger = get_logger(__name__)
router = APIRouter()


def _record_auth_event(*, request: Request, event_code: str, message: str,
                       status: str, severity: str, username: str | None = None,
                       actor_user_id: int | None = None, subject_user_id: int | None = None,
                       detail: dict | None = None, db=None) -> None:
    context = get_request_context(request)
    record_system_log(
        category="auth", event_code=event_code, message=message,
        status=status, severity=severity, detail=detail,
        actor_user_id=actor_user_id, actor_username_snapshot=username,
        subject_user_id=subject_user_id, tenant_id=context.get("tenant_id"),
        request_id=context.get("request_id"), http_method=context.get("http_method"),
        http_path=context.get("http_path"), user_agent=context.get("user_agent"),
        db=db, commit=db is None,
    )


@router.post("/auth/register", response_model=ApiResponse[RegisterOut])
def register(
    body: AuthRequest,
    request: Request,
    _rl: None = Depends(rate_limit("auth", per_minute=None)),  # 使用全局配置
):
    """用户注册：创建账户，密码 bcrypt 哈希存储。

    示例: POST /api/auth/register  Body: {"username":"zhangsan","password":"123456"}
    """
    username = (body.username or "").strip()
    password = body.password or ""

    # 账号/密码为空：明确返回 40001，供前端映射中文提示
    if not username or not password:
        logger.warning("[auth] register failed: empty username or password")
        _record_auth_event(
            request=request, event_code="auth.register.failed",
            message="用户注册失败", status="failed", severity="warning",
            detail={"reason": "missing_credentials"},
        )
        raise BusinessException(code=40001, message="请输入账号和密码", status_code=400)

    db = SessionLocal()
    try:
        existing = db.query(User).filter(User.username == username).first()
        if existing:
            logger.warning("[auth] register failed: username=%s already exists", username)
            _record_auth_event(
                request=request, event_code="auth.register.failed",
                message="用户注册失败", status="failed", severity="warning",
                username=username, detail={"reason": "username_exists"},
            )
            raise BusinessException(code=40901, message="该账号已被注册，请直接登录", status_code=409)

        user = User(
            username=username,
            password_hash=hash_password(password),
        )
        db.add(user)
        db.flush()
        _record_auth_event(
            request=request, event_code="auth.register.success",
            message="用户注册成功", status="success", severity="info",
            username=username, actor_user_id=user.id, subject_user_id=user.id,
            detail={"fields": ["username"]}, db=db,
        )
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
    username = (body.username or "").strip()
    password = body.password or ""

    # 账号/密码为空：明确返回 40001
    if not username or not password:
        logger.warning("[auth] login failed: empty username or password")
        _record_auth_event(
            request=request, event_code="auth.login.failed",
            message="用户登录失败", status="failed", severity="warning",
            detail={"reason": "missing_credentials"},
        )
        raise BusinessException(code=40001, message="请输入账号和密码", status_code=400)

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.username == username).first()
        if user is None:
            logger.warning("[auth] login failed: username=%s not found", username)
            _record_auth_event(
                request=request, event_code="auth.login.failed",
                message="用户登录失败", status="failed", severity="warning",
                username=username, detail={"reason": "user_not_found"},
            )
            raise BusinessException(code=40401, message="账号不存在，请先注册", status_code=401)

        if not user.password_hash or not verify_password(password, user.password_hash):
            logger.warning("[auth] login failed: username=%s bad password", username)
            _record_auth_event(
                request=request, event_code="auth.login.failed",
                message="用户登录失败", status="failed", severity="warning",
                username=username, subject_user_id=user.id,
                detail={"reason": "invalid_password"},
            )
            raise BusinessException(code=40102, message="密码错误，请重新输入", status_code=401)

        token = create_token(user.id, user.username)
        _record_auth_event(
            request=request, event_code="auth.login.success",
            message="用户登录成功", status="success", severity="info",
            username=user.username, actor_user_id=user.id, subject_user_id=user.id,
            detail={"fields": ["username"]},
        )
        logger.info("[auth] login success: id=%d username=%s", user.id, username)
        return ApiResponse(
            code=200,
            message="ok",
            data=LoginOut(
                message="login success",
                token=token,
                user=UserBrief(
                    id=user.id,
                    username=user.username,
                    roles=[r.get("role_name", "") for r in get_user_roles(user.id) if r.get("role_name")],
                ),
            ),
        )
    finally:
        db.close()
