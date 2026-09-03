"""Agent 工具集：ToolManager 统一管理所有工具。

用法:
    from app.services.tools import tool_manager, TOOL_REGISTRY, TOOL_DEFINITIONS
    from app.services.tools.execution_kernel import tool_execution_kernel
    tool_execution_kernel.execute("get_fund_info", {"fund_name": "新能源基金"})
"""
from app.core.logger import get_logger

logger = get_logger(__name__)


class ToolManager:
    """工具管理器：注册、查询、执行工具。

    单例模式，全局唯一实例 tool_manager。
    """

    def __init__(self):
        self._tools: dict[str, object] = {}  # name → BaseTool 实例

    def register(self, tool) -> None:
        """注册一个 BaseTool 实例。"""
        name = tool.name
        if name in self._tools:
            logger.warning("[tools] overwriting tool: %s", name)
        self._tools[name] = tool
        logger.info("[tools] registered: %s", name)

    def get_tool(self, name: str):
        """根据名称获取工具实例。"""
        return self._tools.get(name)

    def list_tools(self) -> list:
        """列出所有已注册工具。"""
        return list(self._tools.values())

    def list_names(self) -> list[str]:
        """列出所有工具名称。"""
        return list(self._tools.keys())

    def execute(self, name: str, **kwargs) -> dict:
        """执行指定工具。

        Args:
            name:   工具名称
            **kwargs: 工具参数

        Returns:
            工具执行结果，失败返回 {"error": "..."}
        """
        tool = self._tools.get(name)
        if not tool:
            return {"error": f"未知工具: {name}"}
        try:
            logger.info("[tools] executing %s args=%s", name, kwargs)
            result = tool.execute(**kwargs)
            logger.info("[tools] %s done", name)
            return result
        except TypeError as e:
            return {"error": f"参数错误: {e}"}
        except Exception as e:
            logger.error("[tools] %s failed: %s", name, e)
            return {"error": str(e)}

    def get_registry(self) -> dict:
        """返回 {name: callable} 映射（向后兼容 TOOL_REGISTRY）。"""
        return {name: tool.execute for name, tool in self._tools.items()}

    def get_definitions(self) -> list[dict]:
        """返回 OpenAI function calling 工具定义列表（向后兼容 TOOL_DEFINITIONS）。"""
        return [tool.to_openai_schema() for tool in self._tools.values()]

    def get_planner_schemas(self) -> list[dict]:
        """返回 Planner 可用的工具描述列表。"""
        return [tool.to_planner_schema() for tool in self._tools.values()]


# 全局单例
tool_manager = ToolManager()


# ---- 注册各工具 ----
from app.services.tools.fund_tool import FundTool
from app.services.tools.calculator_tool import CalculatorTool
from app.services.tools.risk_tool import RiskTool
from app.services.tools.knowledge_tool import KnowledgeTool
from app.services.tools.risk_analysis_tool import RiskAnalysisTool
from app.services.tools.portfolio_analysis_tool import PortfolioAnalysisTool
from app.services.tools.financial_data_tool import FinancialDataTool

tool_manager.register(FundTool())
tool_manager.register(CalculatorTool())
tool_manager.register(RiskTool())
tool_manager.register(KnowledgeTool())
tool_manager.register(RiskAnalysisTool())
tool_manager.register(PortfolioAnalysisTool())
tool_manager.register(FinancialDataTool())

# ---- 向后兼容导出 ----
TOOL_REGISTRY = tool_manager.get_registry()
TOOL_DEFINITIONS = tool_manager.get_definitions()
