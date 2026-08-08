"""Agent Trace 服务：记录 Agent 执行的完整链路。

提供 trace 的创建、步骤追加、完成、查询功能。
所有操作失败时静默降级，不影响主业务流。
"""
import json
import uuid
from datetime import datetime

from app.db.database import SessionLocal
from app.db.models import AgentTrace, AgentTraceStep
from app.core.logger import get_logger

logger = get_logger(__name__)


def _safe(func):
    """装饰器：trace 操作失败时静默降级，不抛异常。"""
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except Exception as e:
            logger.warning("[trace] operation failed (degraded): %s", e)
            return None
    return wrapper


@_safe
def create_trace(
    user_id: int,
    query: str,
    mode: str = "reflection",
    session_id: int | None = None,
    request_id: str | None = None,
) -> int | None:
    """创建一条 Agent 执行追踪记录。

    Args:
        user_id:    用户 ID
        query:      用户问题
        mode:       执行模式（direct / planning / reflection）
        session_id: 关联的会话 ID（可为空）
        request_id: 请求唯一标识（默认自动生成 UUID）

    Returns:
        trace_id (int)，失败返回 None
    """
    db = SessionLocal()
    try:
        trace = AgentTrace(
            user_id_fk=user_id,
            session_id_fk=session_id,
            request_id=request_id or str(uuid.uuid4()),
            query=query,
            mode=mode,
            status="running",
        )
        db.add(trace)
        db.commit()
        db.refresh(trace)
        trace_id = trace.id
        logger.info("[trace] created: trace_id=%d user=%d mode=%s", trace_id, user_id, mode)
        return trace_id
    finally:
        db.close()


@_safe
def add_trace_step(
    trace_id: int,
    step_type: str,
    step_name: str | None = None,
    input_data: dict | None = None,
    output_data: dict | None = None,
    duration_ms: int | None = None,
) -> int | None:
    """向已有 trace 追加一个执行步骤。

    Args:
        trace_id:    追踪 ID
        step_type:   步骤类型（planner / memory / rag / tool / generation / reflection）
        step_name:   步骤名称（如工具名称）
        input_data:  输入数据（自动转 JSON）
        output_data: 输出数据（自动转 JSON，截断至 4000 字符）
        duration_ms: 步骤耗时（毫秒）

    Returns:
        step_id (int)，失败返回 None
    """
    db = SessionLocal()
    try:
        input_json = json.dumps(input_data, ensure_ascii=False) if input_data else None
        output_str = json.dumps(output_data, ensure_ascii=False) if output_data else None
        if output_str and len(output_str) > 4000:
            output_str = output_str[:4000] + "...[truncated]"

        step = AgentTraceStep(
            trace_id_fk=trace_id,
            step_type=step_type,
            step_name=step_name,
            input_data=input_json,
            output_data=output_str,
            duration_ms=duration_ms,
        )
        db.add(step)
        db.commit()
        db.refresh(step)
        logger.info("[trace] step added: trace=%d type=%s name=%s", trace_id, step_type, step_name)
        return step.id
    finally:
        db.close()


@_safe
def finish_trace(trace_id: int, total_tokens: int = 0, status: str = "success") -> None:
    """标记一条 trace 为完成。

    Args:
        trace_id:     追踪 ID
        total_tokens: 总 token 消耗
        status:       最终状态（success / failed）
    """
    db = SessionLocal()
    try:
        trace = db.query(AgentTrace).filter(AgentTrace.id == trace_id).first()
        if trace:
            trace.status = status
            trace.total_tokens = total_tokens
            db.commit()
            logger.info("[trace] finished: trace_id=%d status=%s tokens=%d",
                        trace_id, status, total_tokens)
    finally:
        db.close()


@_safe
def get_trace(trace_id: int, user_id: int) -> dict | None:
    """查询一次完整的 Agent 执行链路（含用户隔离）。

    Args:
        trace_id: 追踪 ID
        user_id:  请求用户 ID

    Returns:
        {trace_id, query, mode, status, total_tokens, steps: [...]}
        无权访问或不存在返回 None
    """
    db = SessionLocal()
    try:
        trace = (
            db.query(AgentTrace)
            .filter(AgentTrace.id == trace_id, AgentTrace.user_id_fk == user_id)
            .first()
        )
        if not trace:
            return None

        steps = (
            db.query(AgentTraceStep)
            .filter(AgentTraceStep.trace_id_fk == trace_id)
            .order_by(AgentTraceStep.created_at)
            .all()
        )

        def _parse_json(raw: str | None):
            if raw:
                try:
                    return json.loads(raw)
                except (json.JSONDecodeError, TypeError):
                    return raw
            return None

        return {
            "trace_id": trace.id,
            "request_id": trace.request_id,
            "query": trace.query,
            "mode": trace.mode,
            "status": trace.status,
            "total_tokens": trace.total_tokens,
            "created_at": trace.created_at.isoformat() if trace.created_at else None,
            "steps": [
                {
                    "step_id": s.id,
                    "type": s.step_type,
                    "name": s.step_name,
                    "input": _parse_json(s.input_data),
                    "output": _parse_json(s.output_data),
                    "duration_ms": s.duration_ms,
                    "created_at": s.created_at.isoformat() if s.created_at else None,
                }
                for s in steps
            ],
        }
    finally:
        db.close()


@_safe
def get_user_traces(user_id: int, limit: int = 20) -> list[dict]:
    """查询用户最近的 Agent 执行记录列表（摘要）。

    Args:
        user_id: 用户 ID
        limit:   返回条数

    Returns:
        [{trace_id, request_id, query, mode, status, total_tokens, created_at}, ...]
    """
    db = SessionLocal()
    try:
        traces = (
            db.query(AgentTrace)
            .filter(AgentTrace.user_id_fk == user_id)
            .order_by(AgentTrace.created_at.desc())
            .limit(limit)
            .all()
        )
        return [
            {
                "id": t.id,
                "request_id": t.request_id,
                "query": t.query[:80],
                "mode": t.mode,
                "status": t.status,
                "total_tokens": t.total_tokens,
                "created_at": t.created_at.isoformat() if t.created_at else None,
            }
            for t in traces
        ]
    finally:
        db.close()
