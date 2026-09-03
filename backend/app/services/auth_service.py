"""RBAC 权限验证引擎。

核心功能:
    1. 查询用户权限码列表
    2. 验证用户是否拥有指定权限
    3. 验证租户隔离
    4. seed 默认角色/权限/租户
"""
from app.db.database import SessionLocal
from app.db.models import User, UserRole, Role, Permission, RolePermission, Tenant
from app.core.logger import get_logger

logger = get_logger(__name__)

# 预定义权限码
PERMISSION_CODES = [
    "agent.chat",
    "agent.tool",
    "agent.memory",
    "agent.knowledge",
    "agent.trace",
    "agent.evaluate",
]

# 角色 → 权限映射
ROLE_PERMISSION_MAP = {
    "admin":    ["agent.chat", "agent.tool", "agent.memory", "agent.knowledge", "agent.trace", "agent.evaluate"],
    "manager":  ["agent.chat", "agent.tool", "agent.memory", "agent.knowledge", "agent.trace"],
    "user":     ["agent.chat", "agent.tool", "agent.memory"],
    "readonly": ["agent.chat"],
}

# Tool 权限等级唯一由 RBAC 角色推导，避免业务入口各自硬编码。
ROLE_USER_LEVEL = {
    "admin": "admin",
    "manager": "premium",
    "user": "basic",
    "readonly": "basic",
}


def get_user_level(user_id: int) -> str:
    """根据用户当前 RBAC 角色解析 Tool 权限等级。"""
    roles = get_user_roles(user_id)
    levels = [ROLE_USER_LEVEL.get(r["role_name"], "basic") for r in roles]
    if "admin" in levels:
        return "admin"
    if "premium" in levels:
        return "premium"
    return "basic"


def get_user_permissions(user_id: int) -> list[str]:
    """获取用户的所有权限码。

    Args:
        user_id: 用户 ID

    Returns:
        权限码列表，如 ["agent.chat", "agent.tool", "agent.memory"]
    """
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            return []

        # 查询用户角色 → 角色权限
        codes = (
            db.query(Permission.code)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .join(UserRole, UserRole.role_id == RolePermission.role_id)
            .filter(UserRole.user_id == user_id)
            .distinct()
            .all()
        )
        return [c[0] for c in codes]
    finally:
        db.close()


def has_permission(user_id: int, permission_code: str) -> bool:
    """检查用户是否拥有指定权限。

    Args:
        user_id:         用户 ID
        permission_code: 权限码，如 "agent.chat"

    Returns:
        True if 用户拥有该权限
    """
    codes = get_user_permissions(user_id)
    return permission_code in codes


def get_user_roles(user_id: int) -> list[dict]:
    """获取用户的角色列表。

    Returns:
        [{role_id, role_name, description}]
    """
    db = SessionLocal()
    try:
        rows = (
            db.query(Role.id, Role.name, Role.description)
            .join(UserRole, UserRole.role_id == Role.id)
            .filter(UserRole.user_id == user_id)
            .all()
        )
        return [{"role_id": r[0], "role_name": r[1], "description": r[2]} for r in rows]
    finally:
        db.close()


def assign_role(user_id: int, role_name: str) -> dict | None:
    """为用户分配角色。

    Args:
        user_id:   用户 ID
        role_name: 角色名 (admin / manager / user / readonly)

    Returns:
        {user_id, role_name, role_id} 或 None
    """
    db = SessionLocal()
    try:
        role = db.query(Role).filter(Role.name == role_name).first()
        if not role:
            logger.warning("[rbac] role not found: %s", role_name)
            return None

        # 幂等
        existing = db.query(UserRole).filter(
            UserRole.user_id == user_id,
            UserRole.role_id == role.id,
        ).first()
        if existing:
            return {"user_id": user_id, "role_name": role_name, "role_id": role.id}

        ur = UserRole(user_id=user_id, role_id=role.id)
        db.add(ur)
        db.commit()
        db.refresh(ur)
        logger.info("[rbac] assigned role %s to user %d", role_name, user_id)
        return {"user_id": user_id, "role_name": role_name, "role_id": role.id}
    except Exception as e:
        logger.error("[rbac] assign_role failed: %s", e)
        db.rollback()
        return None
    finally:
        db.close()


def remove_role(user_id: int, role_name: str) -> bool:
    """移除用户的指定角色。"""
    db = SessionLocal()
    try:
        role = db.query(Role).filter(Role.name == role_name).first()
        if not role:
            return False

        deleted = db.query(UserRole).filter(
            UserRole.user_id == user_id,
            UserRole.role_id == role.id,
        ).delete()
        db.commit()
        if deleted:
            logger.info("[rbac] removed role %s from user %d", role_name, user_id)
        return deleted > 0
    except Exception as e:
        logger.error("[rbac] remove_role failed: %s", e)
        db.rollback()
        return False
    finally:
        db.close()


def list_all_roles() -> list[dict]:
    """列出所有角色及权限。"""
    db = SessionLocal()
    try:
        roles = db.query(Role).all()
        result = []
        for role in roles:
            perms = [p.code for p in role.permissions]
            result.append({
                "id": role.id,
                "name": role.name,
                "description": role.description,
                "permissions": perms,
            })
        return result
    finally:
        db.close()


def list_all_permissions() -> list[dict]:
    """列出所有权限定义。"""
    db = SessionLocal()
    try:
        perms = db.query(Permission).all()
        return [{"id": p.id, "code": p.code, "description": p.description} for p in perms]
    finally:
        db.close()


# ============================================================
# Seed 数据
# ============================================================

def seed_rbac_defaults() -> None:
    """初始化默认租户、角色、权限（幂等）。"""
    db = SessionLocal()
    try:
        # 1. 默认租户
        if not db.query(Tenant).first():
            t = Tenant(name="default", description="默认租户")
            db.add(t)
            db.commit()
            logger.info("[rbac] seeded default tenant")

        # 2. 权限
        existing_perms = db.query(Permission.code).all()
        existing_codes = {p[0] for p in existing_perms}
        for code in PERMISSION_CODES:
            if code not in existing_codes:
                db.add(Permission(code=code, description=f"权限: {code}"))
        db.commit()

        # 3. 角色 + 关联
        existing_roles = db.query(Role.name).all()
        existing_names = {r[0] for r in existing_roles}
        for role_name, perm_codes in ROLE_PERMISSION_MAP.items():
            if role_name not in existing_names:
                role = Role(name=role_name, description=f"{role_name} 角色")
                db.add(role)
                db.flush()
                for code in perm_codes:
                    perm = db.query(Permission).filter(Permission.code == code).first()
                    if perm:
                        db.add(RolePermission(role_id=role.id, permission_id=perm.id))
        db.commit()

        logger.info("[rbac] seed complete: %d roles, %d permissions",
                   db.query(Role).count(), db.query(Permission).count())
    finally:
        db.close()
