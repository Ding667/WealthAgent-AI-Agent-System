"""Conversation Memory API：会话管理与消息查询。"""
from fastapi import APIRouter, Depends, HTTPException

from app.services.conversation_service import (
    create_session,
    get_user_sessions,
    get_session,
    get_session_messages,
    delete_session,
)
from app.db.models import User
from app.core.security import get_current_user
from app.core.logger import get_logger

logger = get_logger(__name__)
router = APIRouter()


@router.post("/conversations")
def create_conversation(
    title: str = "新对话",
    current_user: User = Depends(get_current_user),
):
    """创建新会话。

    需要 Authorization header: Bearer <token>
    """
    session = create_session(user_id=current_user.id, title=title)
    logger.info("[conv] user=%d created session=%d", current_user.id, session.id)
    return {
        "session_id": session.id,
        "title": session.title,
        "created_at": session.created_at.isoformat(),
    }


@router.get("/conversations")
def list_conversations(current_user: User = Depends(get_current_user)):
    """查询当前用户的所有会话列表。

    需要 Authorization header: Bearer <token>
    """
    sessions = get_user_sessions(current_user.id)
    return [
        {
            "session_id": s.id,
            "title": s.title,
            "created_at": s.created_at.isoformat(),
        }
        for s in sessions
    ]


@router.get("/conversations/{session_id}/messages")
def get_conversation_messages(
    session_id: int,
    current_user: User = Depends(get_current_user),
):
    """查询指定会话的全部消息。

    需要 Authorization header: Bearer <token>
    仅允许访问属于自己的会话。
    """
    # 权限校验：会话必须属于当前用户
    session = get_session(session_id, current_user.id)
    if session is None:
        raise HTTPException(status_code=404, detail="会话不存在或无权访问")

    messages = get_session_messages(session_id)
    return [
        {
            "message_id": m.id,
            "role": m.role,
            "content": m.content,
            "created_at": m.created_at.isoformat(),
        }
        for m in messages
    ]


@router.delete("/conversations/{session_id}")
def delete_conversation(
    session_id: int,
    current_user: User = Depends(get_current_user),
):
    """删除指定会话及其所有消息。

    需要 Authorization header: Bearer <token>
    仅允许删除属于自己的会话。
    """
    deleted = delete_session(session_id, current_user.id)
    if not deleted:
        raise HTTPException(status_code=404, detail="会话不存在或无权删除")
    logger.info("[conv] user=%d deleted session=%d", current_user.id, session_id)
    return {"message": "会话已删除", "session_id": session_id}
