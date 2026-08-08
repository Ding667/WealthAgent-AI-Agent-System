"""ManagerAgent：智能路由分发管理器。

职责:
    1. 分析用户问题，判断需要调用哪些 Agent
    2. 按序调度 ResearchAgent → RiskAgent → AdvisorAgent
    3. 汇总结果，生成最终回答
    4. 管理 Agent 间上下文传递

路由策略:
    - 含"分析"/"风险"/"回撤" → 调度 RiskAgent
    - 含"建议"/"推荐"/"配置" → 调度 AdvisorAgent
    - 默认: ResearchAgent → RiskAgent → AdvisorAgent (完整链路)
"""

import json
import time

from app.agents.base_agent import BaseAgent
from app.agents.research_agent import ResearchAgent
from app.agents.risk_agent import RiskAgent
from app.agents.advisor_agent import AdvisorAgent
from app.core.logger import get_logger

logger = get_logger(__name__)


class ManagerAgent(BaseAgent):
    """智能路由管理器。

    根据用户问题语义，自动选择要执行的 Agent 链路。
    支持完整链路（Research → Risk → Advisor）和部分链路。

    上下文传递:
        每个 Agent 的输出放入 context[agent_name] = {output, data}
        下游 Agent 通过 context 获取上游结果。
    """

    name = "manager"
    description = "智能路由分发管理器：分析用户问题，自动选择合适的 Agent 链路"
    tools = []  # Manager 不直接调用工具

    # ---- 子 Agent 实例（延迟创建） ----
    _research: ResearchAgent | None = None
    _risk: RiskAgent | None = None
    _advisor: AdvisorAgent | None = None

    @property
    def research(self) -> ResearchAgent:
        if self._research is None:
            self._research = ResearchAgent()
        return self._research

    @property
    def risk(self) -> RiskAgent:
        if self._risk is None:
            self._risk = RiskAgent()
        return self._risk

    @property
    def advisor(self) -> AdvisorAgent:
        if self._advisor is None:
            self._advisor = AdvisorAgent()
        return self._advisor

    # ============================================================
    # 路由分析
    # ============================================================
    def _analyze_query(self, query: str) -> dict:
        """分析用户问题，决定路由策略。

        Returns:
            {need_research, need_risk, need_advisor, strategy, reason}
        """
        q = query.lower()

        # 关键词检测
        research_kw = ["基金", "查询", "资料", "信息", "什么", "介绍", "了解"]
        risk_kw = ["风险", "回撤", "波动", "夏普", "亏损", "安全", "稳健"]
        advisor_kw = ["建议", "推荐", "配置", "组合", "怎么投", "如何选择",
                      "哪个好", "比较", "该怎么"]

        has_research = any(kw in q for kw in research_kw)
        has_risk = any(kw in q for kw in risk_kw)
        has_advisor = any(kw in q for kw in advisor_kw)

        # 策略判定
        if has_advisor or has_risk:
            # 需要分析和建议 → 完整链路
            need_research = True
            need_risk = True
            need_advisor = True
            strategy = "full"
            reason = "问题涉及基金分析和建议，启用完整链路"
        elif has_research:
            # 仅信息查询
            need_research = True
            need_risk = False
            need_advisor = False
            strategy = "research_only"
            reason = "问题仅涉及基金信息查询"
        else:
            # 简单对话 → 也走完整链路但轻量
            need_research = True
            need_risk = True
            need_advisor = True
            strategy = "full"
            reason = "通用查询，启用完整综合分析链路"

        logger.info("[manager] routing: strategy=%s reason=%s", strategy, reason)
        return {
            "need_research": need_research,
            "need_risk": need_risk,
            "need_advisor": need_advisor,
            "strategy": strategy,
            "reason": reason,
        }

    # ============================================================
    # 主执行
    # ============================================================
    def run(
        self,
        user_id: int,
        query: str,
        context: dict | None = None,
        trace_id: int | None = None,
    ) -> dict:
        """执行 Multi-Agent 协作流程。

        流程:
            1. 分析问题 → 决定路由策略
            2. 按序执行 Agent（上下文传递）
            3. LLM 汇总生成最终回答
        """
        context = context or {}
        t0 = time.time()
        logger.info("[manager] start: user=%d query=%s", user_id, query[:60])

        # ---- 1. 路由分析 ----
        routing = self._analyze_query(query)
        total_tokens = 0

        # Trace: routing decision
        self._add_trace_step(trace_id, "manager", "manager_routing",
                             input_data={"query": query[:200]},
                             output_data=routing)

        # ---- 2. 执行 ResearchAgent ----
        research_result = None
        if routing["need_research"]:
            t_research = time.time()
            research_result = self.research.run(
                user_id=user_id,
                query=query,
                context=context,
                trace_id=trace_id,
            )
            research_ms = int((time.time() - t_research) * 1000)
            total_tokens += research_result.get("tokens", 0)

            context["research"] = {
                "output": research_result["output"],
                "data": research_result.get("data", {}),
            }

            # Trace: research complete
            self._add_trace_step(trace_id, "research", "manager_research_done",
                                 output_data={
                                     "success": research_result["success"],
                                     "output_len": len(research_result["output"]),
                                 },
                                 duration_ms=research_ms)

        # ---- 3. 执行 RiskAgent ----
        risk_result = None
        if routing["need_risk"]:
            t_risk = time.time()
            risk_result = self.risk.run(
                user_id=user_id,
                query=query,
                context=context,
                trace_id=trace_id,
            )
            risk_ms = int((time.time() - t_risk) * 1000)
            total_tokens += risk_result.get("tokens", 0)

            context["risk"] = {
                "output": risk_result["output"],
                "data": risk_result.get("data", {}),
            }

            # Trace: risk complete
            self._add_trace_step(trace_id, "risk", "manager_risk_done",
                                 output_data={
                                     "success": risk_result["success"],
                                     "output_len": len(risk_result["output"]),
                                 },
                                 duration_ms=risk_ms)

        # ---- 4. 执行 AdvisorAgent ----
        advisor_result = None
        if routing["need_advisor"]:
            t_advisor = time.time()
            advisor_result = self.advisor.run(
                user_id=user_id,
                query=query,
                context=context,
                trace_id=trace_id,
            )
            advisor_ms = int((time.time() - t_advisor) * 1000)
            total_tokens += advisor_result.get("tokens", 0)

            context["advisor"] = {
                "output": advisor_result["output"],
                "data": advisor_result.get("data", {}),
            }

            # Trace: advisor complete
            self._add_trace_step(trace_id, "advisor", "manager_advisor_done",
                                 output_data={
                                     "success": advisor_result["success"],
                                     "output_len": len(advisor_result["output"]),
                                 },
                                 duration_ms=advisor_ms)

        # ---- 5. LLM 汇总最终回答 ----
        ctx_summary = self._summarize_context(context)

        system_prompt = (
            "你是一个专业的财富管理 AI 助手。请基于 Multi-Agent 团队的分析结果，"
            "为用户生成一份综合、清晰、易读的最终回答。\n\n"
            "要求:\n"
            "- 用自然语言组织，避免生硬的数据堆砌\n"
            "- 关键数据用加粗或表格展示\n"
            "- 如果某个 Agent 没有结果，如实说明\n"
            "- 回答最后附上分析来源说明"
        )
        user_message = f"""## 用户问题
{query}

## Multi-Agent 分析结果
{ctx_summary}

## 路由策略
{routing['strategy']} — {routing['reason']}

请综合以上信息，生成最终回答。"""

        try:
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ]
            final_content, usage = self._call_llm(
                messages, temperature=0.3, max_tokens=3000,
            )
            total_tokens += usage.get("total_tokens", 0)
        except Exception as e:
            logger.error("[manager] LLM synthesis failed: %s", e)
            # 回退：直接拼接各 Agent 输出
            parts = ["## 综合分析报告\n"]
            if research_result:
                parts.append(research_result["output"])
            if risk_result:
                parts.append(risk_result["output"])
            if advisor_result:
                parts.append(advisor_result["output"])
            if not parts[1:]:
                parts.append("（所有 Agent 均未产出结果）")
            final_content = "\n\n---\n\n".join(parts)
            logger.warning("[manager] fallback to raw concatenation")

        duration_ms = int((time.time() - t0) * 1000)
        logger.info("[manager] done: strategy=%s tokens=%d duration=%dms",
                    routing["strategy"], total_tokens, duration_ms)

        # Trace: final synthesis
        self._add_trace_step(trace_id, "manager", "manager_final",
                             output_data={
                                 "answer_len": len(final_content),
                                 "strategy": routing["strategy"],
                             },
                             duration_ms=duration_ms)

        return self._make_result(
            success=True,
            output=final_content,
            data={
                "routing": routing,
                "research_done": research_result is not None,
                "risk_done": risk_result is not None,
                "advisor_done": advisor_result is not None,
                "agent_results": {
                    "research": research_result,
                    "risk": risk_result,
                    "advisor": advisor_result,
                },
            },
            tokens=total_tokens,
            duration_ms=duration_ms,
        )
