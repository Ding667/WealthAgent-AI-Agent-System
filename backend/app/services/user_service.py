"""User 业务逻辑层。

负责用户的增删查，所有数据库操作集中于此，
route 层只负责接收 HTTP 请求并调用本模块。
"""
from app.db.database import SessionLocal
from app.db.models import User


def create_user(username: str) -> tuple[User | None, str]:
    """创建新用户。

    Args:
        username: 用户名，必须唯一

    Returns:
        (User, "created")      — 创建成功
        (None,  "exists")      — 用户名已存在
    """
    db = SessionLocal()
    try:
        existing = db.query(User).filter(User.username == username).first()
        if existing:
            return (None, "exists")

        user = User(username=username)
        db.add(user)
        db.commit()
        db.refresh(user)
        return (user, "created")
    finally:
        db.close()


def get_user(user_id: int) -> User | None:
    """按 id 查询用户。

    Args:
        user_id: 用户主键 id

    Returns:
        User 对象，不存在则返回 None
    """
    db = SessionLocal()
    try:
        return db.query(User).filter(User.id == user_id).first()
    finally:
        db.close()


def get_users() -> list[User]:
    """获取所有用户列表（按创建时间升序）。

    Returns:
        User 对象列表
    """
    db = SessionLocal()
    try:
        return db.query(User).order_by(User.created_at.asc()).all()
    finally:
        db.close()
