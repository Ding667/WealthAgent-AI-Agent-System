"""Memory 接口层：仅负责 HTTP 请求/响应，数据库操作委托给 service 层。"""
from fastapi import APIRouter, Depends

from app.services.memory_service import add_memory, get_memories, delete_memory
from app.db.models import User
from app.core.security import get_current_user
from app.core.exceptions import BusinessException
from app.schemas.memory import MemoryOut, MemoryCreateOut, MemoryDeleteOut
from app.schemas.response import ApiResponse

router = APIRouter()


@router.post("/memory", response_model=ApiResponse[MemoryCreateOut])
def create_memory(content: str, current_user: User = Depends(get_current_user), memory_type: str = "general"):
    """添加一条用户记忆。

    示例: POST /api/memory?content=用户名字叫张三&memory_type=name
    """
    m, status = add_memory(user_id=current_user.id, content=content, memory_type=memory_type)
    return ApiResponse(
        code=200,
        message="ok",
        data=MemoryCreateOut(
            message=f"memory {status}",
            id=m.id,
            user_id=m.user_id_fk,
            content=m.content,
            memory_type=m.memory_type,
            status=status,
            created_at=m.created_at,
        ),
    )


@router.get("/memory", response_model=ApiResponse[list[MemoryOut]])
def list_memories(current_user: User = Depends(get_current_user)):
    """查询当前用户的全部记忆。"""
    memories = get_memories(user_id=current_user.id)
    return ApiResponse(
        code=200,
        message="ok",
        data=[MemoryOut.from_orm_obj(m) for m in memories],
    )


@router.delete("/memory/{memory_id}", response_model=ApiResponse[MemoryDeleteOut])
def remove_memory(memory_id: int, current_user: User = Depends(get_current_user)):
    """删除指定记忆。

    示例: DELETE /api/memory/3
    """
    ok = delete_memory(memory_id)
    if ok:
        return ApiResponse(
            code=200,
            message="ok",
            data=MemoryDeleteOut(message="memory deleted", id=memory_id),
        )
    raise BusinessException(code=40401, message="memory not found", status_code=404)
