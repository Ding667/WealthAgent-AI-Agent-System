"""Memory 业务逻辑层。

负责记忆的增删查 + 去重更新，所有数据库操作集中于此，
route 层只负责接收 HTTP 请求并调用本模块。
"""
from app.db.database import SessionLocal
from app.db.models import Memory


def _find_existing(user_id: int, memory_type: str) -> Memory | None:
    """查找同一用户下相同 memory_type 的已有记录。

    Args:
        user_id:     用户标识（整数，对应 users.id）
        memory_type: 记忆分类

    Returns:
        匹配的 Memory 对象，不存在则返回 None
    """
    db = SessionLocal()
    try:
        return (
            db.query(Memory)
            .filter(
                Memory.user_id_fk == user_id,
                Memory.memory_type == memory_type,
            )
            .first()
        )
    finally:
        db.close()


def add_memory(
    user_id: int, content: str, memory_type: str = "general"
) -> tuple[Memory, str]:
    """保存或更新一条记忆（按 user_id + memory_type 去重）。

    - 同类型不存在 → INSERT，返回 ("created")
    - 同类型存在且内容相同 → SKIP，返回 ("skipped")
    - 同类型存在但内容不同 → UPDATE，返回 ("updated")

    Args:
        user_id:     用户标识（整数，对应 users.id）
        content:     记忆内容（如 "用户名字叫张三"）
        memory_type: 记忆分类（name / hobby / profession / preference / general）

    Returns:
        (Memory 对象, status)  — status ∈ {"created", "updated", "skipped"}
    """
    existing = _find_existing(user_id, memory_type)

    # ---- 情况1: 同类型不存在 → 新建 ----
    if existing is None:
        db = SessionLocal()
        try:
            memory = Memory(
                user_id_fk=user_id,
                content=content,
                memory_type=memory_type,
            )
            db.add(memory)
            db.commit()
            db.refresh(memory)
            return (memory, "created")
        finally:
            db.close()

    # ---- 情况2: 内容完全相同 → 跳过 ----
    if existing.content == content:
        return (existing, "skipped")

    # ---- 情况3: 内容不同 → 更新 ----
    db = SessionLocal()
    try:
        db.query(Memory).filter(Memory.id == existing.id).update(
            {"content": content}
        )
        db.commit()
        updated = db.query(Memory).filter(Memory.id == existing.id).first()
        return (updated, "updated")
    finally:
        db.close()


def get_memories(user_id: int) -> list[Memory]:
    """查询某用户的所有记忆。

    Args:
        user_id: 用户标识

    Returns:
        Memory 对象列表（按创建时间升序）
    """
    db = SessionLocal()
    try:
        return (
            db.query(Memory)
            .filter(Memory.user_id_fk == user_id)
            .order_by(Memory.created_at.asc())
            .all()
        )
    finally:
        db.close()


def delete_memory(memory_id: int) -> bool:
    """根据 id 删除一条记忆。

    Args:
        memory_id: 记忆主键 id

    Returns:
        True 表示删除成功，False 表示记录不存在
    """
    db = SessionLocal()
    try:
        memory = db.query(Memory).filter(Memory.id == memory_id).first()
        if memory is None:
            return False
        db.delete(memory)
        db.commit()
        return True
    finally:
        db.close()
