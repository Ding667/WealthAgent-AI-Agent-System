-- 首次创建数据库时自动执行（docker-entrypoint-initdb.d 机制）
-- 第一阶段不建业务表，仅验证初始化脚本可用
SELECT 'WealthAgent database initialized' AS message;
