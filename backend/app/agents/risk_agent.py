"""RiskAgent：风险分析专家。

职责:
    1. 风险指标分析：调用 analyze_risk 获取回撤、波动率、夏普比率等
    2. 收益计算：调用 calculate_return 计算预期收益
    3. 综合风险报告：LLM 合成风险评估
"""

import json
import time

from app.agents.base_agent import BaseAgent
from app.core.logger import get_logger

logger = get_logger(__name__)


class RiskAgent(BaseAgent):
    """风险分析专家。

    工具:
        - analyze_risk:     风险指标分析（回撤/波动率/夏普/贝塔）
        - calculate_return: 投资收益计算（复利）
    """

    name = "risk"
    description = "风险分析专家：分析基金的最大回撤、波动率、夏普比率等风险指标，计算预期收益"
    tools = ["analyze_risk", "calculate_return"]

    def run(
        self,
        user_id: int,
        query: str,
        context: dict | None = None,
        trace_id: int | None = None,
    ) -> dict:
        """执行风险分析。

        流程:
            1. 提取基金名称（从 query + context）
            2. 逐基金执行 analyze_risk
            3. 可选: calculate_return
            4. LLM 合成风险报告
        """
        t0 = time.time()
        logger.info("[risk] start: user=%d query=%s", user_id, query[:60])

        # ---- 1. 提取基金名称 ----
        fund_names = self._extract_fund_names(query, context)

        # ---- 2. 风险分析 ----
        risk_results = []
        for fname in fund_names[:3]:
            result = self._execute_tool("analyze_risk", fund_name=fname)
            risk_results.append({
                "fund_name": fname,
                "found": result.get("found", False),
                "data": result.get("data"),
            })

        # Trace: risk analysis step
        self._add_trace_step(trace_id, "tool", "risk_analysis",
                             input_data={"funds": fund_names[:3]},
                             output_data={
                                 "analyzed": sum(1 for r in risk_results if r["found"]),
                                 "funds": [r["fund_name"] for r in risk_results],
                             })

        risk_text = ""
        for rr in risk_results:
            if rr["found"]:
                d = rr["data"]
                risk_text += (
                    f"## {d['fund_name']} 风险分析\n"
                    f"- 风险等级: {d.get('risk_level', 'N/A')}\n"
                    f"- 最大回撤: {d.get('max_drawdown', 'N/A')}\n"
                    f"- 年化波动率: {d.get('volatility', 'N/A')}\n"
                    f"- 夏普比率: {d.get('sharpe_ratio', 'N/A')}\n"
                    f"- Beta: {d.get('beta', 'N/A')}\n"
                    f"- 风险总结: {d.get('risk_summary', 'N/A')}\n"
                )
            else:
                risk_text += f"## {rr['fund_name']}\n（无风险数据）\n"

        # ---- 3. 收益计算（如相关） ----
        calc_text = ""
        if "收益" in query or "回报" in query or "return" in query.lower():
            try:
                calc_result = self._execute_tool(
                    "calculate_return", principal=100000, rate=8, years=3,
                )
                if "error" not in calc_result:
                    calc_text = (
                        f"## 收益计算示例（10万元/8%/3年）\n"
                        f"- 本金: {calc_result['principal']} 元\n"
                        f"- 年化收益率: {calc_result['rate']}%\n"
                        f"- 投资年限: {calc_result['years']} 年\n"
                        f"- 总收益: {calc_result['total_return']} 元\n"
                        f"- 最终金额: {calc_result['final_amount']} 元\n"
                        f"- 计算方式: {calc_result.get('formula', '复利')}\n"
                    )
            except Exception as e:
                logger.warning("[risk] calculate_return failed: %s", e)

            # Trace: calculator step
            self._add_trace_step(trace_id, "tool", "risk_calculator",
                                 input_data={"has_return_query": True},
                                 output_data={"calculated": bool(calc_text)})

        # ---- 4. LLM 合成风险报告 ----
        system_prompt = (
            "你是一个专业的金融风险分析师。请根据风险指标数据，生成一份"
            "清晰的风险评估报告。报告应包括：风险概述、各基金风险对比、"
            "适合的投资者类型。使用表格展示关键风险指标对比。"
        )
        ctx_summary = self._summarize_context(context)
        user_message = f"""## 用户问题
{query}

## 上游分析结果
{ctx_summary if ctx_summary else '（无）'}

## 风险指标数据
{risk_text}

## 收益计算
{calc_text if calc_text else '（未触发收益计算）'}

请生成结构化的风险评估报告。"""

        try:
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ]
            content, usage = self._call_llm(messages, temperature=0.3)
            tokens = usage.get("total_tokens", 0)
        except Exception as e:
            logger.error("[risk] LLM synthesis failed: %s", e)
            content = f"## 风险评估\n\n{risk_text}\n\n{calc_text}\n\n（AI 合成失败: {e}）"
            tokens = 0

        duration_ms = int((time.time() - t0) * 1000)
        logger.info("[risk] done: tokens=%d duration=%dms", tokens, duration_ms)

        return self._make_result(
            success=True,
            output=content,
            data={
                "risk_results": risk_results,
                "calc_performed": bool(calc_text),
            },
            tokens=tokens,
            duration_ms=duration_ms,
        )
