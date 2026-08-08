"""ResearchAgent：基金资料查询 + RAG 知识搜索。

职责:
    1. RAG 搜索：从知识库和用户长期记忆中检索相关上下文
    2. 基金信息查询：调用 get_fund_info 获取基金详情
    3. 综合研究：将 RAG 结果与基金数据融合为研究报告
"""

import json
import time

from app.agents.base_agent import BaseAgent
from app.core.logger import get_logger

logger = get_logger(__name__)


class ResearchAgent(BaseAgent):
    """基金资料查询与知识搜索专家。

    工具:
        - get_fund_info: 查询基金基本信息
    能力:
        - RAG 语义搜索（知识库 + 用户长期记忆）
        - 基金模糊匹配
    """

    name = "research"
    description = "基金资料查询与RAG知识搜索：检索基金基本信息、知识库参考内容、用户长期记忆"
    tools = ["get_fund_info"]

    def run(
        self,
        user_id: int,
        query: str,
        context: dict | None = None,
        trace_id: int | None = None,
    ) -> dict:
        """执行研究查询。

        流程:
            1. RAG 搜索 → 获取知识库 + 记忆上下文
            2. 提取基金名称 → 调用 get_fund_info
            3. LLM 合成研究报告
        """
        t0 = time.time()
        logger.info("[research] start: user=%d query=%s", user_id, query[:60])

        # ---- 1. RAG 搜索 ----
        rag_data = {"memory_count": 0, "knowledge_count": 0}
        rag_text = ""

        try:
            from app.services.rag_service import build_context
            rag = build_context(user_id=user_id, query=query)

            parts = []
            if rag.get("memory_context"):
                rag_data["memory_count"] = len(rag["memory_context"])
                parts.append("## 用户长期记忆\n" + "\n".join(
                    f"- {m}" for m in rag["memory_context"]
                ))
            if rag.get("knowledge_context"):
                rag_data["knowledge_count"] = len(rag["knowledge_context"])
                knowledge_chunks = [
                    c for c in rag["knowledge_context"] if c.get("score", 0) > 0.3
                ]
                if knowledge_chunks:
                    parts.append("## 知识库参考\n" + "\n".join(
                        f"- [{c['score']:.2f}] {c['content']}"
                        for c in knowledge_chunks
                    ))
            rag_text = "\n\n".join(parts) if parts else "（未找到相关上下文）"
        except Exception as e:
            logger.warning("[research] RAG failed: %s", e)
            rag_text = f"（RAG 暂时不可用: {e}）"

        # Trace: RAG step
        self._add_trace_step(trace_id, "rag", "research_rag",
                             input_data={"query": query[:200]},
                             output_data=rag_data)

        # ---- 2. 基金信息查询 ----
        fund_names = self._extract_fund_names(query, context)
        fund_results = []
        for fname in fund_names[:3]:  # 最多查 3 个
            result = self._execute_tool("get_fund_info", fund_name=fname)
            fund_results.append({
                "fund_name": fname,
                "found": result.get("found", False),
                "data": result.get("data"),
            })

        # Trace: fund query step
        self._add_trace_step(trace_id, "tool", "research_fund_query",
                             input_data={"funds": fund_names[:3]},
                             output_data={
                                 "found": sum(1 for r in fund_results if r["found"]),
                                 "funds": [r["fund_name"] for r in fund_results],
                             })

        fund_text = ""
        for fr in fund_results:
            if fr["found"]:
                data = fr["data"]
                if isinstance(data, list):
                    data = data[0] if data else {}
                fund_text += (
                    f"## {fr['fund_name']}\n"
                    f"- 类型: {data.get('type', 'N/A')}\n"
                    f"- 投资方向: {data.get('direction', 'N/A')}\n"
                    f"- 风险等级: {data.get('risk_level', 'N/A')}\n"
                    f"- 管理费: {data.get('management_fee', 'N/A')}\n"
                    f"- 基金经理: {data.get('fund_manager', 'N/A')}\n"
                    f"- 净值: {data.get('net_value', 'N/A')}\n"
                )
            else:
                fund_text += f"## {fr['fund_name']}\n（未找到该基金数据）\n"

        # ---- 3. LLM 合成研究报告 ----
        system_prompt = (
            "你是一个专业的金融研究分析师。请根据提供的资料，生成一份"
            "清晰、结构化的研究报告。报告应包括：摘要、关键发现、数据来源。"
        )
        user_message = f"""## 用户问题
{query}

## RAG 上下文
{rag_text}

## 基金信息
{fund_text}

请生成一份结构化的研究报告。"""

        try:
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ]
            content, usage = self._call_llm(messages, temperature=0.3)
            tokens = usage.get("total_tokens", 0)
        except Exception as e:
            logger.error("[research] LLM synthesis failed: %s", e)
            content = f"## 研究报告\n\n{rag_text}\n\n{fund_text}\n\n（注：AI 合成失败，以上为原始数据: {e}）"
            tokens = 0

        duration_ms = int((time.time() - t0) * 1000)
        logger.info("[research] done: tokens=%d duration=%dms", tokens, duration_ms)

        return self._make_result(
            success=True,
            output=content,
            data={
                "rag": rag_data,
                "funds_queried": fund_names,
                "fund_results": fund_results,
            },
            tokens=tokens,
            duration_ms=duration_ms,
        )
