-- ============================================================
-- WealthAgent 数据库初始化脚本（docker-entrypoint-initdb.d）
-- 仅在 PostgreSQL 首次初始化（空数据目录）时执行一次。
--
-- 职责：只做「数据库级」初始化，不建业务表。
--   业务表统一由 backend 容器的 entrypoint.sh 通过
--   SQLAlchemy Base.metadata.create_all() 创建（ORM 单一来源）。
--
-- 注意：
--   1. 这里不建 users 等业务表，避免与 ORM create_all 重复/冲突，
--      也避免增量迁移（backend/migrations/*.sql）在建表前引用不存在的表。
--   2. 当前 postgres:16-alpine 镜像未预装 pgvector 扩展，且向量检索走
--      Python 内存扫描（vector_service._USE_PGVECTOR=False），故此处不安装
--      vector 扩展。未来启用 pgvector 时需：
--        - 将镜像替换为 pgvector/pgvector:pg16
--        - 在此恢复: CREATE EXTENSION IF NOT EXISTS vector;
-- ============================================================

-- 标记初始化完成
SELECT 'WealthAgent database initialized' AS message;
