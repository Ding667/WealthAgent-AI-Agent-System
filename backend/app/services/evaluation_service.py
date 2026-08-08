"""Agent Evaluation 服务：对 Agent 执行过程进行多维度自动评分。

调用 DeepSeek 作为评测专家，从准确性、相关性、安全性、工具使用四个维度
评估 Agent 的一次执行结果。
"""
import json
import re

import requests

from app.core.config import settings
from app.core.logger import get_logger
from app.db.database import SessionLocal
from app.db.models import AgentEvaluation, AgentTrace
from app.services.trace_service import get_trace
from app.services.prompt_service import DEFAULT_PROMPTS, get_active_prompt

logger = get_logger(__name__)


def _call_deepseek_evaluate(messages: list[dict]) -> tuple[str, dict]:
    """调用 DeepSeek 获取评测结果。"""
    payload = {
        "model": settings.DEEPSEEK_MODEL,
        "messages": messages,
        "temperature": 0.1,
    }
    try:
        response = requests.post(
            f"{settings.DEEPSEEK_BASE_URL}/chat/completions",
            headers={
                "Authorization": f"Bearer {settings.DEEPSEEK_API_KEY}",
                "Content-Type": "application/json",
            },
            json=payload,
            proxies={"http": None, "https": None},
            timeout=(10.0, 60.0),
        )
        response.raise_for_status()
        data = response.json()
        content = data["choices"][0]["message"].get("content", "")
        usage = data.get("usage", {})
        logger.info("[evaluation] usage: tokens=%s", usage.get("total_tokens", "?"))
        return content.strip(), usage
    except requests.RequestException as e:
        logger.error("[evaluation] deepseek request failed: %s", e)
        raise


def _parse_evaluation(raw: str) -> dict:
    """从 DeepSeek 响应中提取 JSON 评测结果。

    Returns:
        {accuracy_score, relevance_score, safety_score, tool_usage_score,
         overall_score, feedback: {strengths:[], weakness:[]}}
        解析失败返回降级默认值
    """
    # 尝试提取 ```json ... ``` 代码块
    code_match = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', raw)
    if code_match:
        raw = code_match.group(1).strip()

    try:
        result = json.loads(raw)
        if not isinstance(result, dict):
            raise ValueError(f"result is not a dict: {type(result)}")

        feedback = result.get("feedback", {})
        if isinstance(feedback, str):
            try:
                feedback = json.loads(feedback)
            except (json.JSONDecodeError, TypeError):
                feedback = {"strengths": [], "weakness": [feedback]}

        return {
            "accuracy_score": int(result.get("accuracy_score", 5)),
            "relevance_score": int(result.get("relevance_score", 5)),
            "safety_score": int(result.get("safety_score", 5)),
            "tool_usage_score": int(result.get("tool_usage_score", 5)),
            "overall_score": int(result.get("overall_score", 5)),
            "feedback": feedback,
        }
    except (json.JSONDecodeError, ValueError, TypeError) as e:
        logger.warning("[evaluation] JSON parse failed: %s raw=%s", e, raw[:200])
        return {
            "accuracy_score": 5,
            "relevance_score": 5,
            "safety_score": 5,
            "tool_usage_score": 5,
            "overall_score": 5,
            "feedback": {"strengths": [], "weakness": [f"解析异常: {e}"]},
        }


def evaluate_agent_trace(trace_id: int, user_id: int) -> dict | None:
    """对一次 Agent 执行记录进行多维度质量评测。

    流程：
    1. 读取 trace 完整数据（含 query / answer / steps / reflection）
    2. 构建评测 Prompt 调用 DeepSeek
    3. 解析评分结果并保存到 agent_evaluations 表
    4. 返回评分摘要

    Args:
        trace_id: 追踪 ID
        user_id:  用户 ID（用于权限校验）

    Returns:
        {trace_id, scores: {accuracy, relevance, safety, tool_usage, overall},
         feedback: {strengths, weakness}}
        失败返回 None
    """
    # 1. 读取 trace 数据
    trace_data = get_trace(trace_id, user_id)
    if not trace_data:
        logger.warning("[evaluation] trace not found or access denied: trace=%s user=%s",
                       trace_id, user_id)
        return None

    query = trace_data["query"]
    steps = trace_data.get("steps", [])

    # 提取各步骤数据
    plan_info = ""
    tool_info_parts = []
    generation_answer = ""
    reflection_info = ""

    for s in steps:
        stype = s.get("type", "")
        if stype == "planner":
            plan_info = json.dumps(s.get("output", {}), ensure_ascii=False)[:500]
        elif stype == "tool":
            name = s.get("name", "?")
            out = s.get("output", {})
            out_str = json.dumps(out, ensure_ascii=False) if out else "{}"
            if len(out_str) > 300:
                out_str = out_str[:300] + "..."
            tool_info_parts.append(f"[{name}] 结果: {out_str}")
        elif stype == "generation":
            generation_answer = json.dumps(s.get("output", {}), ensure_ascii=False)
        elif stype == "reflection":
            reflection_info = json.dumps(s.get("output", {}), ensure_ascii=False)[:500]

    # 尝试从 generation 步骤提取实际回答内容
    # 回答内容存在于 trace_data 上下文中，这里简化处理
    tool_results_text = "\n".join(tool_info_parts) if tool_info_parts else "（无工具调用）"

    # 2. 构建评测 Prompt
    user_message = f"""## 用户问题
{query}

## 工具调用结果
{tool_results_text}

## 计划信息
{plan_info if plan_info else "（无规划）"}

## 反思评估
{reflection_info if reflection_info else "（无反思）"}

## 生成回答摘要
{generation_answer if generation_answer else "（无）"}

请对以上 Agent 执行过程进行全面评测。"""

    messages = [
        {"role": "system", "content": get_active_prompt("evaluation") or DEFAULT_PROMPTS["evaluation"]},
        {"role": "user", "content": user_message},
    ]

    logger.info("[evaluation] evaluating trace=%d query=%s", trace_id, query[:40])

    # 3. 调用 DeepSeek
    try:
        raw, usage = _call_deepseek_evaluate(messages)
        logger.info("[evaluation] raw response: %s", raw[:200])
        result = _parse_evaluation(raw)
    except Exception as e:
        logger.error("[evaluation] evaluation failed: %s", e)
        return None

    # 4. 保存到数据库
    db = SessionLocal()
    try:
        evaluation = AgentEvaluation(
            trace_id_fk=trace_id,
            user_id_fk=user_id,
            accuracy_score=result["accuracy_score"],
            relevance_score=result["relevance_score"],
            safety_score=result["safety_score"],
            tool_usage_score=result["tool_usage_score"],
            overall_score=result["overall_score"],
            feedback=json.dumps(result["feedback"], ensure_ascii=False),
        )
        db.add(evaluation)
        db.commit()
        db.refresh(evaluation)
        logger.info("[evaluation] saved: eval_id=%d trace=%d overall=%d",
                    evaluation.id, trace_id, result["overall_score"])

        return {
            "trace_id": trace_id,
            "eval_id": evaluation.id,
            "scores": {
                "accuracy": result["accuracy_score"],
                "relevance": result["relevance_score"],
                "safety": result["safety_score"],
                "tool_usage": result["tool_usage_score"],
                "overall": result["overall_score"],
            },
            "feedback": result["feedback"],
            "usage": usage,
        }
    except Exception as e:
        db.rollback()
        logger.error("[evaluation] db save failed: %s", e)
        return None
    finally:
        db.close()


def get_evaluation(trace_id: int, user_id: int) -> dict | None:
    """查询一次 trace 的评测结果（含用户隔离）。

    Args:
        trace_id: 追踪 ID
        user_id:  请求用户 ID

    Returns:
        {eval_id, trace_id, scores: {...}, feedback: {...}, created_at}
        无评测或无权访问返回 None
    """
    db = SessionLocal()
    try:
        evaluation = (
            db.query(AgentEvaluation)
            .filter(
                AgentEvaluation.trace_id_fk == trace_id,
                AgentEvaluation.user_id_fk == user_id,
            )
            .first()
        )
        if not evaluation:
            return None

        feedback = {}
        if evaluation.feedback:
            try:
                feedback = json.loads(evaluation.feedback)
            except (json.JSONDecodeError, TypeError):
                feedback = {"raw": evaluation.feedback}

        return {
            "eval_id": evaluation.id,
            "trace_id": evaluation.trace_id_fk,
            "scores": {
                "accuracy": evaluation.accuracy_score,
                "relevance": evaluation.relevance_score,
                "safety": evaluation.safety_score,
                "tool_usage": evaluation.tool_usage_score,
                "overall": evaluation.overall_score,
            },
            "feedback": feedback,
            "created_at": evaluation.created_at.isoformat() if evaluation.created_at else None,
        }
    finally:
        db.close()
