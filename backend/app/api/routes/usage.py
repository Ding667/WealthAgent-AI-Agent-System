"""AI 使用统计接口：查询当前用户的 Token 消耗记录。"""
from fastapi import APIRouter, Depends

from app.services.usage_service import get_user_usage
from app.db.models import User
from app.core.security import get_current_user

router = APIRouter()


@router.get("/usage")
def list_usage(current_user: User = Depends(get_current_user)):
    """查询当前用户的 AI 使用统计（最近 50 条，按时间倒序）。

    需要 Authorization header: Bearer <token>

    示例: GET /api/usage
    """
    records = get_user_usage(user_id=current_user.id)
    return [
        {
            "id": r.id,
            "request_id": r.request_id,
            "model": r.model,
            "prompt_tokens": r.prompt_tokens,
            "completion_tokens": r.completion_tokens,
            "total_tokens": r.total_tokens,
            "api_type": r.api_type,
            "created_at": r.created_at.isoformat(),
        }
        for r in records
    ]
