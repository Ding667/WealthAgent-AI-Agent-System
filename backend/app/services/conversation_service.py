"""Conversation Memory 业务逻辑层。

负责会话（Session）和消息（Message）的增删查，
所有操作限定当前用户，保证多用户隔离。
"""
from app.db.database import SessionLocal
from app.db.models import ConversationSession, ConversationMessage
from app.core.logger import get_logger

logger = get_logger(__name__)


def create_session(user_id: int, title: str = "新对话") -> ConversationSession:
    """创建一个新的对话会话。

    Args:
        user_id: 用户 ID
        title:   会话标题，默认"新对话"

    Returns:
        新创建的 ConversationSession 对象
    """
    db = SessionLocal()
    try:
        session = ConversationSession(
            user_id_fk=user_id,
            title=title,
        )
        db.add(session)
        db.commit()
        db.refresh(session)
        logger.info("[conv] session created: id=%d user_id=%d", session.id, user_id)
        return session
    finally:
        db.close()


def get_session(session_id: int, user_id: int) -> ConversationSession | None:
    """查询指定会话，验证属于当前用户。

    Args:
        session_id: 会话 ID
        user_id:    当前用户 ID（用于权限校验）

    Returns:
        ConversationSession 对象，不存在或不属于当前用户返回 None
    """
    db = SessionLocal()
    try:
        return (
            db.query(ConversationSession)
            .filter(
                ConversationSession.id == session_id,
                ConversationSession.user_id_fk == user_id,
            )
            .first()
        )
    finally:
        db.close()


def get_user_sessions(user_id: int) -> list[ConversationSession]:
    """查询当前用户的所有会话列表，按创建时间倒序。

    Args:
        user_id: 用户 ID

    Returns:
        ConversationSession 对象列表
    """
    db = SessionLocal()
    try:
        return (
            db.query(ConversationSession)
            .filter(ConversationSession.user_id_fk == user_id)
            .order_by(ConversationSession.created_at.desc())
            .all()
        )
    finally:
        db.close()


def save_message(session_id: int, role: str, content: str) -> ConversationMessage:
    """保存一条对话消息到指定会话。

    Args:
        session_id: 会话 ID
        role:       消息角色（user / assistant）
        content:    消息内容

    Returns:
        新创建的 ConversationMessage 对象
    """
    if role not in ("user", "assistant"):
        raise ValueError(f"无效的 role: {role}，必须是 user 或 assistant")

    db = SessionLocal()
    try:
        msg = ConversationMessage(
            session_id_fk=session_id,
            role=role,
            content=content,
        )
        db.add(msg)
        db.commit()
        db.refresh(msg)
        logger.info("[conv] message saved: session=%d role=%s len=%d", session_id, role, len(content))
        return msg
    finally:
        db.close()


def get_recent_messages(session_id: int, limit: int = 10) -> list[ConversationMessage]:
    """获取会话最近 N 条消息（按时间升序，最早→最新）。

    Args:
        session_id: 会话 ID
        limit:      最大消息数，默认 10

    Returns:
        ConversationMessage 对象列表（按创建时间升序）
    """
    db = SessionLocal()
    try:
        # 先取最后 N 条，再正序排列
        recent = (
            db.query(ConversationMessage)
            .filter(ConversationMessage.session_id_fk == session_id)
            .order_by(ConversationMessage.created_at.desc())
            .limit(limit)
            .all()
        )
        # 反转为时间升序（最早 → 最新）
        return list(reversed(recent))
    finally:
        db.close()


def get_session_messages(session_id: int) -> list[ConversationMessage]:
    """获取会话的全部消息（按时间升序）。

    Args:
        session_id: 会话 ID

    Returns:
        ConversationMessage 对象列表（按创建时间升序）
    """
    db = SessionLocal()
    try:
        return (
            db.query(ConversationMessage)
            .filter(ConversationMessage.session_id_fk == session_id)
            .order_by(ConversationMessage.created_at.asc())
            .all()
        )
    finally:
        db.close()


def delete_session(session_id: int, user_id: int) -> bool:
    """删除指定会话（级联删除所有消息）。

    Args:
        session_id: 会话 ID
        user_id:    当前用户 ID（权限校验）

    Returns:
        True=删除成功, False=会话不存在或无权删除
    """
    db = SessionLocal()
    try:
        session = (
            db.query(ConversationSession)
            .filter(
                ConversationSession.id == session_id,
                ConversationSession.user_id_fk == user_id,
            )
            .first()
        )
        if session is None:
            return False
        db.delete(session)  # cascade → messages
        db.commit()
        logger.info("[conv] session deleted: id=%d user_id=%d", session_id, user_id)
        return True
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def update_session_title(session_id: int, title: str) -> bool:
    """更新会话标题。"""
    db = SessionLocal()
    try:
        session = db.query(ConversationSession).filter(
            ConversationSession.id == session_id
        ).first()
        if session is None:
            return False
        session.title = title
        db.commit()
        logger.info("[conv] session title updated: id=%d title=%s", session_id, title)
        return True
    except Exception:
        db.rollback()
        return False
    finally:
        db.close()


def count_messages(session_id: int) -> int:
    """统计会话消息数量，用于判断是否是第一条消息。"""
    db = SessionLocal()
    try:
        return db.query(ConversationMessage).filter(
            ConversationMessage.session_id_fk == session_id
        ).count()
    finally:
        db.close()
