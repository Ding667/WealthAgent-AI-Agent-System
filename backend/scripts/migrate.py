"""数据库迁移脚本：WealthAgent 单一建表入口。

职责（按顺序）：
    1. 通过 ORM Base.metadata.create_all() 创建全部业务表（单一来源）
    2. 按文件名顺序执行增量 migration SQL（backend/migrations/*.sql）

设计原因：
    - 解决「SQL 增量迁移 + ORM create_all」双建表源冲突。
    - 业务表结构以 models.py 为唯一真相来源（create_all），
      migrations/*.sql 只承载 create_all 无法表达的增量（索引、ALTER、种子约束），
      且全部幂等（IF NOT EXISTS / ADD COLUMN IF NOT EXISTS）。
    - 顺序保证：先建表，再跑增量迁移，避免迁移引用不存在的 users 等基础表。
    - 不在此安装 pgvector 扩展：postgres:16-alpine 镜像未预装该扩展，
      且当前向量检索走 Python 内存扫描（vector_service._USE_PGVECTOR=False）。

运行方式：
    Docker 内由 entrypoint.sh 调用；本地开发可手动执行：
        cd backend && python scripts/migrate.py
"""
import sys
from pathlib import Path

# 确保 backend 根目录在 sys.path，使 `from app...` 可导入
# （`python scripts/migrate.py` 时 sys.path[0] 是 scripts/ 而非 backend/）
_BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from app.db.database import Base, engine
from app.db import models  # noqa: F401  导入以注册全部模型到 Base.metadata


def _create_tables(conn) -> None:
    """通过 ORM 创建全部业务表（已存在的表跳过，checkfirst 默认开启）。"""
    Base.metadata.create_all(bind=conn)


def _apply_migrations(conn) -> list[str]:
    """按文件名顺序执行 migrations/*.sql，返回已应用的文件名列表。"""
    migrations_dir = Path(__file__).resolve().parent.parent / "migrations"
    applied: list[str] = []
    for sql_file in sorted(migrations_dir.glob("*.sql")):
        sql = sql_file.read_text(encoding="utf-8")
        conn.exec_driver_sql(sql)
        applied.append(sql_file.name)
    return applied


def run() -> int:
    """执行完整迁移，返回进程退出码。"""
    # engine.begin() 提供事务上下文：全部成功才提交，异常则回滚。
    # DDL 在 PostgreSQL 中是事务性的，保证迁移原子性。
    with engine.begin() as conn:
        _create_tables(conn)
        applied = _apply_migrations(conn)

    print(f"[migrate] done: tables ensured, migrations applied={len(applied)}")
    for name in applied:
        print(f"  - {name}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(run())
    except Exception as exc:  # noqa: BLE001  顶层兜底，打印后以非零码退出
        print(f"[migrate] FAILED: {exc}", file=sys.stderr)
        import traceback

        traceback.print_exc()
        sys.exit(1)
