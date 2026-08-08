"""Memory 相关 Pydantic schema。"""
from datetime import datetime

from pydantic import BaseModel


class MemoryOut(BaseModel):
    """记忆查询输出。"""
    id: int
    user_id: int
    content: str
    memory_type: str
    created_at: datetime

    model_config = {"from_attributes": True}

    @classmethod
    def from_orm_obj(cls, m):
        """从 ORM Memory 对象构造。"""
        return cls(
            id=m.id,
            user_id=m.user_id_fk,
            content=m.content,
            memory_type=m.memory_type,
            created_at=m.created_at,
        )


class MemoryCreateOut(BaseModel):
    """记忆创建输出。"""
    message: str
    id: int
    user_id: int
    content: str
    memory_type: str
    status: str
    created_at: datetime


class MemoryDeleteOut(BaseModel):
    """记忆删除输出。"""
    message: str
    id: int
