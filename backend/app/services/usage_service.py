"""AI Token 使用统计 service：记录和查询每次 AI 调用的消耗。"""
from app.db.database import SessionLocal
from app.db.models import AIUsage as AIUsageModel


def save_usage(
    user_id: int,
    request_id: str,
    model: str,
    usage: dict,
    api_type: str,
) -> AIUsageModel:
    """保存一次 AI 调用消耗。

    Args:
        user_id: 用户 ID
        request_id: 每次 AI 调用的唯一 ID（UUID）
        model: 模型名称，如 deepseek-chat
        usage: {"prompt_tokens": int, "completion_tokens": int, "total_tokens": int}
        api_type: "chat" / "stream"

    Returns:
        创建好的 AIUsage ORM 对象
    """
    db = SessionLocal()
    try:
        record = AIUsageModel(
            user_id_fk=user_id,
            request_id=request_id,
            model=model,
            prompt_tokens=usage.get("prompt_tokens", 0),
            completion_tokens=usage.get("completion_tokens", 0),
            total_tokens=usage.get("total_tokens", 0),
            api_type=api_type,
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return record
    finally:
        db.close()


def get_user_usage(user_id: int, limit: int = 50) -> list[AIUsageModel]:
    """查询用户的 AI 使用记录（按时间倒序）。

    Args:
        user_id: 用户 ID
        limit: 返回条数上限

    Returns:
        AIUsage 列表
    """
    db = SessionLocal()
    try:
        return (
            db.query(AIUsageModel)
            .filter(AIUsageModel.user_id_fk == user_id)
            .order_by(AIUsageModel.created_at.desc())
            .limit(limit)
            .all()
        )
    finally:
        db.close()
