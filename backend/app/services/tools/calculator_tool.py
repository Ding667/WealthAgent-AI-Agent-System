"""投资收益计算工具。"""
from app.services.tools.base_tool import BaseTool, ToolParam
from app.core.logger import get_logger

logger = get_logger(__name__)


class CalculatorTool(BaseTool):

    @property
    def name(self) -> str:
        return "calculate_return"

    @property
    def description(self) -> str:
        return "计算投资产品的预期收益。给定本金、年化收益率和年限，返回最终收益和总金额（复利）"

    @property
    def params(self) -> list[ToolParam]:
        return [
            ToolParam("principal", "number", "投资本金（元）", required=True),
            ToolParam("rate", "number", "年化收益率，如 8 表示 8%", required=True),
            ToolParam("years", "integer", "投资年限，默认 1 年"),
        ]

    def execute(self, principal: float, rate: float, years: int = 1) -> dict:
        logger.info("[calculator_tool] principal=%.2f rate=%.2f%% years=%d", principal, rate, years)
        if principal <= 0:
            return {"error": "本金必须大于 0"}
        rate_decimal = rate / 100.0
        final_amount = round(principal * (1 + rate_decimal) ** years, 2)
        total_return = round(final_amount - principal, 2)
        logger.info("[calculator_tool] result: final=%.2f return=%.2f", final_amount, total_return)
        return {
            "principal": principal,
            "rate": rate,
            "years": years,
            "total_return": total_return,
            "final_amount": final_amount,
            "formula": "复利",
            "source": "simulation",
            "disclaimer": "以上收益计算基于理论复利公式，未考虑实际市场波动、税费等因素，仅供参考。",
        }


# 向后兼容
def calculate_return(principal: float, rate: float, years: int = 1) -> dict:
    return CalculatorTool().execute(principal=principal, rate=rate, years=years)
