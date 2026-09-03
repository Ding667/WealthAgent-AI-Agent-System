"""全局配置：统一从环境变量读取，本地开发提供默认值。

优先级：环境变量 > backend/.env 文件 > 代码默认值
"""
import os
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

# Load the workspace env before backend/.env so a real local secret is not
# silently replaced by the backend development placeholder. Explicit process
# environment variables still win over both files.
_ENV_FILES = [
    Path(__file__).resolve().parents[3] / ".env",
    Path(__file__).resolve().parent.parent.parent / ".env",
]
for _env_file in _ENV_FILES:
    if not _env_file.exists():
        continue
    with open(_env_file, encoding="utf-8") as _f:
        for _line in _f:
            _line = _line.strip()
            if _line and not _line.startswith("#") and "=" in _line:
                _key, _, _val = _line.partition("=")
                _key = _key.strip()
                _val = _val.strip().strip('"').strip("'")
                if _key and _key not in os.environ:
                    os.environ[_key] = _val


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # 应用信息
    APP_NAME: str = "WealthAgent"
    APP_VERSION: str = "0.1.0"

    # 数据库：本地开发默认连 localhost，Docker 中由 compose 注入连 db 服务
    DATABASE_URL: str = "postgresql+psycopg://wealth:wealth_dev_password@localhost:5432/wealth_agent"

    # Redis（Celery broker + 缓存）
    REDIS_URL: str = "redis://localhost:6379/0"

    # AI（预留，第一阶段不使用）
    DEEPSEEK_API_KEY: str = ""  # 生产环境必须在 .env / 环境变量中设置
    DEEPSEEK_BASE_URL: str = "https://api.deepseek.com"
    DEEPSEEK_MODEL: str = "deepseek-chat"

    # CORS：允许前端开发服务器访问
    CORS_ORIGINS: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    # JWT 认证
    # P0-3 修复：移除不安全默认值，强制通过环境变量配置
    JWT_SECRET_KEY: str = ""  # 生产环境必须在 .env / 环境变量中设置
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 60

    # === Phase 10-28: Rate Limiting ===
    RATE_LIMIT_ENABLED: bool = True          # 是否启用限流
    RATE_LIMIT_BACKEND: str = "memory"       # memory / redis
    RATE_LIMIT_CHAT_PER_MINUTE: int = 10     # 聊天接口：每分钟请求数
    RATE_LIMIT_CHAT_PER_HOUR: int = 100      # 聊天接口：每小时请求数
    RATE_LIMIT_UPLOAD_PER_MINUTE: int = 5    # 上传接口：每分钟请求数
    RATE_LIMIT_AUTH_PER_MINUTE: int = 20     # 认证接口：每分钟请求数（防暴力破解）
    RATE_LIMIT_GLOBAL_PER_MINUTE: int = 200  # 全局每分钟请求数上限

    # === Phase 10-29: 生产级监控 ===
    # 日志
    LOG_LEVEL: str = "INFO"                  # DEBUG / INFO / WARNING / ERROR
    LOG_DIR: str = "logs"                    # 日志目录
    LOG_FORMAT_TYPE: str = "text"            # text / json
    LOG_BACKUP_COUNT: int = 5                # 日志文件保留份数
    # 监控
    MONITORING_ENABLED: bool = True          # 是否启用 Prometheus 指标
    METRICS_TOKEN: str = ""                  # /metrics 端点保护 token（空=不验证）
    # 告警
    ALERT_WEBHOOK_URL: str = ""              # 告警 Webhook URL
    ALERT_CHECK_INTERVAL: int = 60           # 告警检测间隔（秒）
    ALERT_LLM_FAILURE_THRESHOLD: float = 0.10   # LLM 失败率告警阈值
    ALERT_TOOL_FAILURE_THRESHOLD: float = 0.20  # Tool 失败率告警阈值
    ALERT_RAG_EMPTY_THRESHOLD: float = 0.50     # RAG 空结果告警阈值
    ALERT_REFLECTION_FAILURE_THRESHOLD: float = 0.30  # Reflection 不通过告警阈值


settings = Settings()
