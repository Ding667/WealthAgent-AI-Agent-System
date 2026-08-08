"""BaseAgent：Multi-Agent 系统基类。

所有专业化 Agent (ResearchAgent / RiskAgent / AdvisorAgent / ManagerAgent)
继承此基类，获得统一的 Trace 集成、LLM 调用、工具执行能力。
"""

import time
import json
from abc import ABC, abstractmethod

import requests

from app.core.config import settings
from app.core.logger import get_logger

logger = get_logger(__name__)


class BaseAgent(ABC):
    """Agent 基类：提供 LLM 调用、工具执行、Trace 集成。

    子类需实现:
        name        — Agent 名称
        description — 功能描述
        tools       — 可用工具列表 (list[str])
        run()       — 核心执行逻辑
    """

    # ---- 子类覆盖 ----
    name: str = "base"
    description: str = "Base Agent"
    tools: list[str] = []

    # ============================================================
    # 抽象方法
    # ============================================================
    @abstractmethod
    def run(
        self,
        user_id: int,
        query: str,
        context: dict | None = None,
        trace_id: int | None = None,
    ) -> dict:
        """执行 Agent 核心逻辑。

        Args:
            user_id:  用户 ID
            query:    用户查询
            context:  上游 Agent 传递的上下文
            trace_id: Trace ID（用于记录步骤）

        Returns:
            {success, output, data, tokens, duration_ms, error}
        """
        ...

    # ============================================================
    # 工具执行
    # ============================================================
    def _execute_tool(self, name: str, **kwargs) -> dict:
        """执行单个工具。

        Args:
            name:   工具名称 (get_fund_info / analyze_risk / calculate_return)
            **kwargs: 工具参数

        Returns:
            工具执行结果
        """
        from app.services.tools import tool_manager

        try:
            result = tool_manager.execute(name, **kwargs)
            return result
        except Exception as e:
            logger.error("[%s] tool '%s' failed: %s", self.name, name, e)
            return {"error": str(e)}

    def _execute_tools_batch(
        self, calls: list[dict],
    ) -> list[dict]:
        """批量执行工具调用。

        Args:
            calls: [{"name": str, "args": dict}, ...]

        Returns:
            [{name, args, result}, ...]
        """
        results = []
        for call in calls:
            t0 = time.time()
            result = self._execute_tool(call["name"], **call.get("args", {}))
            duration_ms = int((time.time() - t0) * 1000)
            results.append({
                "name": call["name"],
                "args": call.get("args", {}),
                "result": result,
                "duration_ms": duration_ms,
            })
        return results

    # ============================================================
    # LLM 调用
    # ============================================================
    def _call_llm(
        self,
        messages: list[dict],
        temperature: float = 0.3,
        max_tokens: int = 2000,
    ) -> tuple[str, dict]:
        """调用 DeepSeek LLM。

        Args:
            messages:    对话消息列表
            temperature: 采样温度
            max_tokens:  最大 token 数

        Returns:
            (content: str, usage: dict)
        """
        payload = {
            "model": settings.DEEPSEEK_MODEL,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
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
            return content, usage
        except requests.RequestException as e:
            logger.error("[%s] LLM call failed: %s", self.name, e)
            raise
        except (KeyError, IndexError) as e:
            logger.error("[%s] LLM response parse failed: %s", self.name, e)
            raise RuntimeError(f"LLM response invalid: {e}")

    # ============================================================
    # Trace 集成
    # ============================================================
    def _add_trace_step(
        self,
        trace_id: int | None,
        step_type: str,
        step_name: str,
        input_data: dict | None = None,
        output_data: dict | None = None,
        duration_ms: int = 0,
    ) -> None:
        """向 Trace 添加步骤。

        Args:
            trace_id:    Trace ID (None 则跳过)
            step_type:   步骤类型 (research / risk / advisor / manager)
            step_name:   步骤名称
            input_data:  输入数据
            output_data: 输出数据
            duration_ms: 耗时毫秒
        """
        if not trace_id:
            return
        try:
            from app.services.trace_service import add_trace_step

            add_trace_step(
                trace_id,
                step_type,
                step_name=step_name,
                input_data=input_data,
                output_data=output_data,
                duration_ms=duration_ms,
            )
        except Exception as e:
            logger.warning("[%s] trace step failed: %s", self.name, e)

    # ============================================================
    # 辅助方法
    # ============================================================
    @staticmethod
    def _summarize_context(context: dict | None) -> str:
        """构建上下文摘要字符串。"""
        if not context:
            return ""
        parts = []
        for key, val in context.items():
            if isinstance(val, dict) and "output" in val:
                preview = str(val["output"])[:300]
                parts.append(f"[{key}]\n{preview}")
            elif isinstance(val, str):
                parts.append(f"[{key}] {val[:300]}")
        return "\n\n".join(parts)

    @staticmethod
    def _extract_fund_names(query: str, context: dict | None = None) -> list[str]:
        """从 query 和 context 中提取基金名称。

        已知基金: 新能源基金 / 债券基金 / 沪深300指数基金 / 混合基金
        """
        known_funds = ["新能源基金", "债券基金", "沪深300指数基金", "混合基金"]
        found = []
        combined = query
        if context:
            ctx_text = json.dumps(context, ensure_ascii=False)
            combined = f"{query} {ctx_text}"
        for fund in known_funds:
            if fund in combined:
                found.append(fund)
        return found if found else list(known_funds)

    @staticmethod
    def _make_result(
        success: bool,
        output: str,
        data: dict | None = None,
        tokens: int = 0,
        duration_ms: int = 0,
        error: str | None = None,
    ) -> dict:
        """构建统一返回结构。"""
        return {
            "success": success,
            "output": output,
            "data": data or {},
            "tokens": tokens,
            "duration_ms": duration_ms,
            "error": error,
        }
