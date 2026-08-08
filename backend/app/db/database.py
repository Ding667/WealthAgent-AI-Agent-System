"""
数据库引擎、会话工厂、ORM基类 —— 全项目唯一的数据库入口。

所有模块统一通过本文件获取 engine / SessionLocal / Base / get_db，
禁止在其他文件中重复创建引擎或定义 Base。
"""
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, scoped_session, sessionmaker

from app.core.config import settings

# ===== 引擎：惰性创建，首次执行 SQL 才真正连接数据库 =====
# P0-4 修复：显式配置连接池参数，避免 SQLAlchemy 默认值不足
engine = create_engine(
    settings.DATABASE_URL,
    pool_size=20,              # 连接池大小（默认 5，生产需要更大）
    max_overflow=10,           # 溢出连接上限（pool_size + max_overflow = 最大 30）
    pool_timeout=10,           # 等待连接的秒数（超时抛 PoolTimeout）
    pool_recycle=1800,         # 连接回收时间（秒，避免 PG 服务端断开）
    pool_pre_ping=True,        # 取连接前 SELECT 1 探活，避免拿到失效连接
    connect_args={
        "client_encoding": "utf8",
    },
    echo=False,                # 生产环境设为 False，调试时可临时改为 True 查看 SQL
)

# ===== P0-5 修复：scoped_session 统一会话管理 =====
# 同一线程内多次调用 SessionLocal() 返回同一个 Session，
# 保证请求内多个服务之间的事务一致性，且不创建额外连接。
_session_factory = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
)
SessionLocal = scoped_session(_session_factory)


def dispose_db_session() -> None:
    """释放当前线程的数据库会话（请求结束或异常时调用）。

    由 FastAPI middleware / 依赖注入在请求生命周期结束时调用，
    确保连接归还连接池。
    """
    SessionLocal.remove()


# ===== ORM 基类：所有模型（ChatHistory / Memory / 未来业务表）都继承它 =====
class Base(DeclarativeBase):
    """ORM 模型基类，代表一张数据库表的抽象。"""


# ===== FastAPI 依赖注入：每个请求自动获取独立会话 =====
def get_db():
    """FastAPI Depends 使用：db: Session = Depends(get_db)

    请求进入 → yield scoped_session 管理的 Session → 请求结束 → scoped_session.remove()
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        SessionLocal.remove()
