"""日志系统：统一控制台 + 文件输出，支持 text/json 双格式。

Phase 10-29 增强：
    - 支持 JSON 结构化日志（LOG_FORMAT_TYPE=json）
    - 通过 settings 统一配置 LOG_DIR / LOG_LEVEL / LOG_BACKUP_COUNT
    - 自动注入 request_id / trace_id（通过 logging Filter）
"""
import json
import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

# --- 格式 ---
LOG_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"
LOG_DATE_FMT = "%Y-%m-%d %H:%M:%S"


class JsonFormatter(logging.Formatter):
    """结构化 JSON 日志格式化器。

    输出格式：
        {"timestamp": "...", "level": "INFO", "logger": "...",
         "message": "...", "request_id": "...", "trace_id": "..."}
    """

    def format(self, record: logging.LogRecord) -> str:
        log_entry = {
            "timestamp": self.formatTime(record, LOG_DATE_FMT),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        # 注入上下文信息（通过 logging Filter 设置）
        for key in ("request_id", "trace_id", "user_id"):
            if hasattr(record, key):
                log_entry[key] = getattr(record, key)

        # 异常信息
        if record.exc_info and record.exc_info[1]:
            log_entry["exception"] = str(record.exc_info[1])
        elif record.exc_text:
            log_entry["exception"] = record.exc_text

        # 额外的 alert 字段（告警日志用）
        if hasattr(record, "alert"):
            log_entry["alert"] = record.alert

        return json.dumps(log_entry, ensure_ascii=False, default=str)


class ContextFilter(logging.Filter):
    """日志上下文过滤器：从线程局部变量注入 request_id / trace_id / user_id。"""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = getattr(record, "request_id", "-")
        record.trace_id = getattr(record, "trace_id", "-")
        record.user_id = getattr(record, "user_id", "-")
        return True


def setup_logging(
    log_dir: str = "logs",
    level: int = logging.INFO,
    format_type: str = "text",
    backup_count: int = 5,
) -> logging.Logger:
    """初始化根日志器：控制台 + 按大小轮转的文件输出。

    调用时机：在 create_app() 中最早调用。

    Args:
        log_dir:       日志目录路径
        level:         日志级别（logging.INFO 等）
        format_type:   格式类型（text / json）
        backup_count:  日志文件最大保留份数
    """
    Path(log_dir).mkdir(parents=True, exist_ok=True)

    root = logging.getLogger()
    root.setLevel(level)

    # 避免 uvicorn reload 导致 handler 重复
    root.handlers.clear()

    # 上下文过滤器（自动注入 request_id / trace_id），
    # 必须挂在 handler 而非 logger 上，否则子 logger 的 log record 不会触发 root logger 的 filter
    ctx_filter = ContextFilter()

    # ---- 控制台（始终使用 text 格式，方便开发）----
    console = logging.StreamHandler(sys.stdout)
    console.setLevel(level)
    console.addFilter(ctx_filter)
    console.setFormatter(logging.Formatter(
        LOG_FORMAT + " | %(request_id)s", LOG_DATE_FMT
    ))
    root.addHandler(console)

    # ---- 文件（支持 text / json 格式）----
    file_handler = RotatingFileHandler(
        Path(log_dir) / "app.log",
        maxBytes=10 * 1024 * 1024,
        backupCount=backup_count,
        encoding="utf-8",
    )
    file_handler.setLevel(level)
    file_handler.addFilter(ctx_filter)

    if format_type == "json":
        file_handler.setFormatter(JsonFormatter())
    else:
        file_handler.setFormatter(logging.Formatter(LOG_FORMAT, LOG_DATE_FMT))
    root.addHandler(file_handler)

    # ---- 错误日志单独文件 ----
    error_handler = RotatingFileHandler(
        Path(log_dir) / "error.log",
        maxBytes=10 * 1024 * 1024,
        backupCount=backup_count,
        encoding="utf-8",
    )
    error_handler.setLevel(logging.ERROR)
    error_handler.addFilter(ctx_filter)
    if format_type == "json":
        error_handler.setFormatter(JsonFormatter())
    else:
        error_handler.setFormatter(logging.Formatter(LOG_FORMAT, LOG_DATE_FMT))
    root.addHandler(error_handler)

    # ---- 抑制第三方库的噪音 ----
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)

    return root


def get_logger(name: str) -> logging.Logger:
    """按模块名获取 logger，约定传入 __name__。"""
    return logging.getLogger(name)
