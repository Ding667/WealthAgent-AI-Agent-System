"""Prometheus metrics 端点：提供 GET /metrics 供 Prometheus 抓取。

端点受简单 token 保护（通过 X-Metrics-Token header 或 query param）。
"""
import os
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import Response

from app.core.config import settings
from app.core.logger import get_logger

logger = get_logger(__name__)
router = APIRouter(tags=["monitoring"])

# metrics 端点保护 token（环境变量 METRICS_TOKEN 或默认值）
_METRICS_TOKEN = os.getenv("METRICS_TOKEN", "")


def _check_metrics_auth(request: Request) -> bool:
    """简单 token 认证：检查 X-Metrics-Token header 或 ?token= 查询参数。"""
    if not _METRICS_TOKEN:
        # 未配置 token → 允许（开发环境）
        return True

    # Header 方式
    header_token = request.headers.get("X-Metrics-Token", "")
    if header_token and header_token == _METRICS_TOKEN:
        return True

    # Query string 方式
    query_token = request.query_params.get("token", "")
    if query_token and query_token == _METRICS_TOKEN:
        return True

    return False


@router.get("/metrics", include_in_schema=False)
def metrics_endpoint(request: Request):
    """Prometheus metrics 端点。

    返回 prometheus_client 生成的标准 text 格式。
    受 METRICS_TOKEN 环境变量保护（为空则跳过认证）。

    配置示例：
        METRICS_TOKEN=my-secret-token  # 生产环境建议设置
    """
    if not _check_metrics_auth(request):
        raise HTTPException(status_code=403, detail="Forbidden: invalid metrics token")

    try:
        from app.monitoring import generate_metrics
        metrics_data = generate_metrics()
    except Exception as e:
        logger.warning("[metrics] generate failed: %s", e)
        metrics_data = b"# metrics generation failed\n"

    return Response(
        content=metrics_data,
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )


@router.get("/metrics/health", include_in_schema=False)
def metrics_health():
    """Metrics 端点健康检查（供 Prometheus 自身监控用）。"""
    return {"status": "ok", "service": "metrics"}
