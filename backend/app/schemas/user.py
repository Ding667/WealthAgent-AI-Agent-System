"""User 相关 Pydantic schema。"""
from datetime import datetime

from pydantic import BaseModel


class UserOut(BaseModel):
    """用户信息输出（不含密码）。"""
    id: int
    username: str
    created_at: datetime

    model_config = {"from_attributes": True}
