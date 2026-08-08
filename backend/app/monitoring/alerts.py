"""Agent 异常告警系统：基于 Trace 数据检测异常，支持日志告警 + Webhook。

告警类型：
    LLM 失败     — DeepSeek API 调用失败率超过阈值
    Tool 失败    — 工具调用失败率超过阈值
    RAG 为空     — 知识库检索空结果率超过阈值
    Reflection 失败 — 自评不通过率超过阈值

使用方式：
    manager = AlertManager(webhook_url="...")
    # 定期调用 check_all() 或各独立 check_*()
    results = manager.check_all()

兼容已有 AgentTrace 系统，通过查询 agent_traces + agent_trace_steps 表计算指标。
"""

import threading
import time
from datetime import datetime, timedelta
from typing import Any

from app.core.config import settings
from app.core.logger import get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# 告警检测器
# ---------------------------------------------------------------------------
class AlertManager:
    """Agent 异常告警管理器。

    检测方式：查询最近一段时间的 AgentTrace/AgentTraceStep 数据，
    计算各类异常比例，超过阈值后触发告警。

    告警输出：
        - 结构化日志（LEVEL=WARNING，包含 alert_type / value / threshold / details）
        - HTTP Webhook（如果配置了 alert_webhook_url）
    """

    # 默认阈值
    DEFAULT_LLM_FAILURE_THRESHOLD = 0.10       # LLM 失败 > 10%
    DEFAULT_TOOL_FAILURE_THRESHOLD = 0.20      # Tool 失败 > 20%
    DEFAULT_RAG_EMPTY_THRESHOLD = 0.50           # RAG 空结果 > 50%
    DEFAULT_REFLECTION_FAILURE_THRESHOLD = 0.30  # Reflection 不通过 > 30%

    def __init__(
        self,
        llm_threshold: float | None = None,
        tool_threshold: float | None = None,
        rag_threshold: float | None = None,
        reflection_threshold: float | None = None,
        lookback_minutes: int = 10,
        dedup_seconds: int = 30,
    ):
        """初始化告警管理器。

        Args:
            llm_threshold:         LLM 失败率告警阈值（0-1），默认 0.10
            tool_threshold:        Tool 失败率告警阈值（0-1），默认 0.20
            rag_threshold:         RAG 空结果率告警阈值（0-1），默认 0.50
            reflection_threshold:  Reflection 不通过率告警阈值（0-1），默认 0.30
            lookback_minutes:      查询最近多少分钟的数据
            dedup_seconds:         同一告警类型去重间隔（秒）
        """
        self.llm_threshold = llm_threshold if llm_threshold is not None else self.DEFAULT_LLM_FAILURE_THRESHOLD
        self.tool_threshold = tool_threshold if tool_threshold is not None else self.DEFAULT_TOOL_FAILURE_THRESHOLD
        self.rag_threshold = rag_threshold if rag_threshold is not None else self.DEFAULT_RAG_EMPTY_THRESHOLD
        self.reflection_threshold = reflection_threshold if reflection_threshold is not None else self.DEFAULT_REFLECTION_FAILURE_THRESHOLD
        self.lookback_minutes = lookback_minutes
        self.dedup_seconds = dedup_seconds

        # 上次告警时间记录（去重用）
        self._last_alert: dict[str, float] = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # 公共接口
    # ------------------------------------------------------------------
    def check_all(self) -> list[dict]:
        """执行所有告警检测，返回触发的告警列表。

        Returns:
            [{alert_type, level, value, threshold, message, timestamp}, ...]
        """
        alerts: list[dict] = []
        alerts.extend(self.check_llm_failure())
        alerts.extend(self.check_tool_failure())
        alerts.extend(self.check_rag_empty())
        alerts.extend(self.check_reflection_failure())
        return alerts

    def check_llm_failure(self) -> list[dict]:
        """检测 LLM 调用失败率是否超过阈值。

        数据来源：agent_trace_steps 中 step_type='generation' 的记录，
        失败 = 对应 trace 的 status='failed'
        """
        try:
            total, failed = _count_step_by_trace_status("generation", self.lookback_minutes)
            return self._evaluate("llm_failure", failed, total, self.llm_threshold,
                                  detail=f"LLM generation: {failed}/{total} failed")
        except Exception as e:
            logger.warning("[alerts] check_llm_failure error: %s", e)
            return []

    def check_tool_failure(self) -> list[dict]:
        """检测工具调用失败率是否超过阈值。

        数据来源：agent_trace_steps 中 step_type='tool' 的记录，
        失败判定：output_data 包含 'error'
        """
        try:
            total, failed = _count_tool_errors(self.lookback_minutes)
            return self._evaluate("tool_failure", failed, total, self.tool_threshold,
                                  detail=f"Tool calls: {failed}/{total} errors")
        except Exception as e:
            logger.warning("[alerts] check_tool_failure error: %s", e)
            return []

    def check_rag_empty(self) -> list[dict]:
        """检测 RAG 检索空结果率是否超过阈值。

        数据来源：agent_trace_steps 中 step_type='rag' 的记录，
        空结果 = output_data 中 chunks=0
        """
        try:
            total, empty = _count_rag_empty(self.lookback_minutes)
            return self._evaluate("rag_empty", empty, total, self.rag_threshold,
                                  detail=f"RAG queries: {empty}/{total} empty")
        except Exception as e:
            logger.warning("[alerts] check_rag_empty error: %s", e)
            return []

    def check_reflection_failure(self) -> list[dict]:
        """检测 Reflection 不通过率是否超过阈值。

        数据来源：agent_trace_steps 中 step_type='reflection' 的记录，
        不通过 = output_data 中 approved=false
        """
        try:
            total, not_approved = _count_reflection_fails(self.lookback_minutes)
            return self._evaluate("reflection_failure", not_approved, total,
                                  self.reflection_threshold,
                                  detail=f"Reflection: {not_approved}/{total} not approved")
        except Exception as e:
            logger.warning("[alerts] check_reflection_failure error: %s", e)
            return []

    # ------------------------------------------------------------------
    # 内部方法
    # ------------------------------------------------------------------
    def _evaluate(self, alert_type: str, failed: int, total: int,
                  threshold: float, detail: str = "") -> list[dict]:
        """评估是否触发告警，并去重。"""
        # 无数据时不告警
        if total == 0:
            return []

        ratio = failed / total

        if ratio <= threshold:
            return []

        # 去重检查
        now = time.time()
        with self._lock:
            last = self._last_alert.get(alert_type, 0)
            if now - last < self.dedup_seconds:
                return []  # 去重
            self._last_alert[alert_type] = now

        # 构造告警
        alert = {
            "alert_type": alert_type,
            "level": "warning",
            "value": round(ratio, 4),
            "threshold": threshold,
            "failed": failed,
            "total": total,
            "detail": detail,
            "timestamp": datetime.now().isoformat(),
        }

        # 结构化日志输出
        logger.warning(
            "[ALERT] type=%s ratio=%.2f%% threshold=%.2f%% detail=%s",
            alert_type, ratio * 100, threshold * 100, detail,
            extra={"alert": alert},
        )

        # Webhook 通知（异步，不阻塞）
        self._send_webhook(alert)

        return [alert]

    def _send_webhook(self, alert: dict) -> None:
        """发送 Webhook 通知（失败不影响主流程）。"""
        webhook_url = _get_webhook_url()
        if not webhook_url:
            return

        try:
            import json as json_module

            def _do_send():
                import urllib.request
                data = json_module.dumps(alert).encode("utf-8")
                req = urllib.request.Request(
                    webhook_url,
                    data=data,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                urllib.request.urlopen(req, timeout=5)

            threading.Thread(target=_do_send, daemon=True).start()
        except Exception as e:
            logger.debug("[alerts] webhook send failed: %s", e)


# ---------------------------------------------------------------------------
# 数据查询辅助函数
# ---------------------------------------------------------------------------
def _count_step_by_trace_status(step_type: str, lookback_minutes: int) -> tuple[int, int]:
    """统计某类 step 的总数 + 关联 trace status=failed 的数量。

    Returns:
        (total_count, failed_count)
    """
    from app.db.database import SessionLocal
    from app.db.models import AgentTrace, AgentTraceStep
    from sqlalchemy import func

    cutoff = datetime.now() - timedelta(minutes=lookback_minutes)

    db = SessionLocal()
    try:
        # 子查询：最近时间的 traces
        sub = (
            db.query(AgentTraceStep.id)
            .join(AgentTrace, AgentTraceStep.trace_id_fk == AgentTrace.id)
            .filter(
                AgentTraceStep.step_type == step_type,
                AgentTraceStep.created_at >= cutoff,
            )
            .subquery()
        )

        total = db.query(func.count()).select_from(sub).scalar() or 0

        failed = (
            db.query(func.count())
            .join(AgentTrace, AgentTraceStep.trace_id_fk == AgentTrace.id)
            .filter(
                AgentTraceStep.step_type == step_type,
                AgentTraceStep.created_at >= cutoff,
                AgentTrace.status == "failed",
            )
            .scalar() or 0
        )

        return total, failed
    finally:
        db.close()


def _count_tool_errors(lookback_minutes: int) -> tuple[int, int]:
    """统计 tool 步骤的总数和错误数。

    错误判定：output_data 中包含 'error' 关键字。

    Returns:
        (total_count, error_count)
    """
    from app.db.database import SessionLocal
    from app.db.models import AgentTraceStep
    from sqlalchemy import func

    cutoff = datetime.now() - timedelta(minutes=lookback_minutes)

    db = SessionLocal()
    try:
        total = (
            db.query(func.count())
            .filter(
                AgentTraceStep.step_type == "tool",
                AgentTraceStep.created_at >= cutoff,
            )
            .scalar() or 0
        )

        # output_data 包含 error 关键词
        failed = (
            db.query(func.count())
            .filter(
                AgentTraceStep.step_type == "tool",
                AgentTraceStep.created_at >= cutoff,
                AgentTraceStep.output_data.ilike('%\"error\"%'),
            )
            .scalar() or 0
        )

        return total, failed
    finally:
        db.close()


def _count_rag_empty(lookback_minutes: int) -> tuple[int, int]:
    """统计 RAG 步骤的总数和空结果数。

    空结果判定：output_data 中包含 '"chunks": 0'。

    Returns:
        (total_count, empty_count)
    """
    from app.db.database import SessionLocal
    from app.db.models import AgentTraceStep
    from sqlalchemy import func

    cutoff = datetime.now() - timedelta(minutes=lookback_minutes)

    db = SessionLocal()
    try:
        total = (
            db.query(func.count())
            .filter(
                AgentTraceStep.step_type == "rag",
                AgentTraceStep.created_at >= cutoff,
            )
            .scalar() or 0
        )

        # output_data 包含 "chunks": 0
        empty = (
            db.query(func.count())
            .filter(
                AgentTraceStep.step_type == "rag",
                AgentTraceStep.created_at >= cutoff,
                AgentTraceStep.output_data.ilike('%\"chunks\"%0%'),
            )
            .scalar() or 0
        )

        return total, empty
    finally:
        db.close()


def _count_reflection_fails(lookback_minutes: int) -> tuple[int, int]:
    """统计 Reflection 步骤的总数和不通过数。

    不通过判定：output_data 中包含 '"approved": false'。

    Returns:
        (total_count, not_approved_count)
    """
    from app.db.database import SessionLocal
    from app.db.models import AgentTraceStep
    from sqlalchemy import func

    cutoff = datetime.now() - timedelta(minutes=lookback_minutes)

    db = SessionLocal()
    try:
        total = (
            db.query(func.count())
            .filter(
                AgentTraceStep.step_type == "reflection",
                AgentTraceStep.created_at >= cutoff,
            )
            .scalar() or 0
        )

        not_approved = (
            db.query(func.count())
            .filter(
                AgentTraceStep.step_type == "reflection",
                AgentTraceStep.created_at >= cutoff,
                AgentTraceStep.output_data.ilike('%\"approved\"%false%'),
            )
            .scalar() or 0
        )

        return total, not_approved
    finally:
        db.close()


def _get_webhook_url() -> str | None:
    """获取告警 Webhook URL（从配置读取）。"""
    try:
        url = getattr(settings, "ALERT_WEBHOOK_URL", None)
        if not url:
            url = None
        return url
    except Exception:
        return None


# ---------------------------------------------------------------------------
# 全局单例（懒加载）
# ---------------------------------------------------------------------------
_alert_manager: AlertManager | None = None
_lock = threading.Lock()


def get_alert_manager() -> AlertManager:
    """获取全局 AlertManager 单例。"""
    global _alert_manager
    if _alert_manager is None:
        with _lock:
            if _alert_manager is None:
                _alert_manager = AlertManager()
    return _alert_manager
