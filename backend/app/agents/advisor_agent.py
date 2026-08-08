"""AdvisorAgent：综合投资建议生成。

职责:
    1. 融合 ResearchAgent + RiskAgent 的分析结果
    2. 生成结构化投资建议
    3. 考虑用户风险偏好（从 RAG Memory 中提取）
"""

import time

from app.agents.base_agent import BaseAgent
from app.core.logger import get_logger

logger = get_logger(__name__)


class AdvisorAgent(BaseAgent):
    """综合投资建议专家。

    输入: ResearchAgent 和 RiskAgent 的分析结果（通过 context）
    输出: 结构化的综合投资建议报告
    """

    name = "advisor"
    description = "综合投资建议专家：基于研究和风险分析结果，生成个性化投资建议"
    tools = []  # Advisor 主要通过 LLM 综合分析

    def run(
        self,
        user_id: int,
        query: str,
        context: dict | None = None,
        trace_id: int | None = None,
    ) -> dict:
        """生成综合投资建议。

        流程:
            1. 汇总上游 ResearchAgent + RiskAgent 的结果
            2. 获取用户长期记忆（偏好）
            3. LLM 生成结构化建议
        """
        t0 = time.time()
        logger.info("[advisor] start: user=%d query=%s", user_id, query[:60])

        # ---- 1. 汇总上游结果 ----
        ctx_summary = self._summarize_context(context)
        if not ctx_summary:
            ctx_summary = "（无上游分析结果）"

        # ---- 2. 获取用户偏好 ----
        user_prefs = ""
        try:
            from app.services.rag_service import build_context
            rag = build_context(user_id=user_id, query=query)
            if rag.get("memory_context"):
                prefs = [m for m in rag["memory_context"]
                         if "preference" in m.lower() or "偏好" in m
                            or "风险" in m]
                if prefs:
                    user_prefs = "## 用户偏好\n" + "\n".join(f"- {p}" for p in prefs)
        except Exception as e:
            logger.warning("[advisor] memory fetch failed: %s", e)

        # Trace: context summary
        self._add_trace_step(trace_id, "advisor", "advisor_synthesis",
                             input_data={"has_context": bool(context)},
                             output_data={"has_user_prefs": bool(user_prefs)})

        # ---- 3. LLM 生成建议 ----
        system_prompt = (
            "你是一个资深的投资顾问，拥有 20 年金融行业经验。"
            "请基于提供的研究和风险分析数据，为用户生成一份综合投资建议。\n\n"
            "报告结构要求:\n"
            "1. 投资概览（一句话总结）\n"
            "2. 各基金对比分析\n"
            "3. 风险收益权衡\n"
            "4. 具体建议（含配置比例）\n"
            "5. 注意事项与免责声明\n\n"
            "格式要求：使用 Markdown，数据用表格展示，建议用分级标题。"
        )
        user_message = f"""## 用户问题
{query}

## 上游分析结果
{ctx_summary}

{user_prefs}

请综合以上信息，生成投资建议报告。"""

        try:
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ]
            content, usage = self._call_llm(messages, temperature=0.3, max_tokens=3000)
            tokens = usage.get("total_tokens", 0)
        except Exception as e:
            logger.error("[advisor] LLM synthesis failed: %s", e)
            content = (
                f"## 投资建议\n\n"
                f"（AI 分析暂时不可用，请稍后重试。以下是原始分析数据供参考：）\n\n"
                f"{ctx_summary}\n\n"
                f"（错误: {e}）"
            )
            tokens = 0

        duration_ms = int((time.time() - t0) * 1000)
        logger.info("[advisor] done: tokens=%d duration=%dms", tokens, duration_ms)

        return self._make_result(
            success=True,
            output=content,
            data={
                "has_upstream_context": bool(context),
                "has_user_prefs": bool(user_prefs),
            },
            tokens=tokens,
            duration_ms=duration_ms,
        )
