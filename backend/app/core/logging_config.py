"""生产日志配置 — JSON 结构化输出，供 ELK / Loki 采集。

uvicorn 启动时通过 --log-config 参数加载:
    uvicorn app.main:app --log-config app/core/logging_config.py
"""
import os

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

LOGGING_CONFIG = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "json": {
            "()": "app.core.logging_config.JSONFormatter",
        },
        "default": {
            "format": "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            "datefmt": "%Y-%m-%dT%H:%M:%S",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "stream": "ext://sys.stdout",
            "formatter": "json",
        },
    },
    "root": {
        "level": LOG_LEVEL,
        "handlers": ["console"],
    },
    "loggers": {
        "uvicorn": {"level": LOG_LEVEL, "handlers": ["console"], "propagate": False},
        "uvicorn.error": {"level": LOG_LEVEL},
        "uvicorn.access": {"level": LOG_LEVEL, "handlers": ["console"], "propagate": False},
        "app": {"level": LOG_LEVEL, "handlers": ["console"], "propagate": False},
    },
}


class JSONFormatter:
    """JSON 结构化日志格式器，兼容 Logstash / Loki。"""

    import json as _json_mod
    import logging as _logging_mod
    from datetime import datetime, timezone

    def format(self, record):
        log_entry = {
            "timestamp": self.datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
        }
        if record.exc_info and record.exc_info[0]:
            log_entry["exception"] = self._logging_mod.Formatter().formatException(record.exc_info)
        return self._json_mod.dumps(log_entry, ensure_ascii=False)
