"""资产配置分析工具：分析用户的股债现金配置比例并给出建议。"""
from app.services.tools.base_tool import BaseTool, ToolParam
from app.core.logger import get_logger

logger = get_logger(__name__)


class PortfolioAnalysisTool(BaseTool):

    @property
    def name(self) -> str:
        return "portfolio_analysis"

    @property
    def description(self) -> str:
        return "分析用户的资产配置（股票/债券/现金比例），评估配置合理性、风险水平并给出调整建议。当用户提供资产配置比例或要求分析投资组合时使用。"

    @property
    def params(self) -> list[ToolParam]:
        return [
            ToolParam("stock_ratio", "number", "股票占比（%），如 60", required=True),
            ToolParam("bond_ratio", "number", "债券占比（%），如 30", required=True),
            ToolParam("cash_ratio", "number", "现金占比（%），如 10", required=True),
        ]

    def execute(self, stock_ratio: float = 0, bond_ratio: float = 0, cash_ratio: float = 0, **kwargs) -> dict:
        logger.info("[portfolio_analysis] stock=%s bond=%s cash=%s", stock_ratio, bond_ratio, cash_ratio)

        total = stock_ratio + bond_ratio + cash_ratio
        if total == 0:
            return {"error": "配置比例不能全为0"}

        # 归一化处理（不要求总和正好100，按比例归一化）
        if abs(total - 100) > 5:
            normalized = {
                "stock": round(stock_ratio / total * 100, 1),
                "bond": round(bond_ratio / total * 100, 1),
                "cash": round(cash_ratio / total * 100, 1),
            }
            note = f"原始比例总和为{total}%，已归一化为100%。"
        else:
            normalized = {
                "stock": round(stock_ratio, 1),
                "bond": round(bond_ratio, 1),
                "cash": round(cash_ratio, 1),
            }
            note = "配置比例合理。"

        # ---- 评估配置 ----
        stock = normalized["stock"]
        bond = normalized["bond"]
        cash = normalized["cash"]

        if stock >= 70:
            risk_level = "高风险"
            assessment = "股票占比过高，组合波动性大，适合风险承受能力强且投资期限较长的投资者。"
            suggestions = [
                "考虑降低股票比例至50%-60%",
                "增加债券配置以降低整体波动",
                "保留至少5%-10%的现金作为应急储备",
            ]
        elif stock >= 40:
            risk_level = "中高风险"
            assessment = "偏股型配置，适合追求增长且能承受一定波动的投资者。"
            suggestions = [
                "当前配置较为积极，确保投资期限在5年以上",
                "可适当增加债券比例以平衡风险",
                "定期再平衡，避免股票比例漂移过高",
            ]
        elif stock >= 20:
            risk_level = "中风险"
            assessment = "均衡型配置，股债比例适中，兼顾增长与稳健。"
            suggestions = [
                "当前配置较为均衡，适合大多数投资者",
                "根据市场情况适时调整股债比例",
                "确保现金比例不低于5%作为应急资金",
            ]
        else:
            risk_level = "低风险"
            assessment = "偏债型配置，注重资金安全和稳定收益。"
            suggestions = [
                "如果投资期限较长，可适当增加股票比例以提高收益",
                "考虑配置部分指数基金抵御通胀",
                "注意债券的久期和信用风险",
            ]

        # 现金占比检查
        if cash > 30:
            suggestions.append("现金占比过高，可能影响长期收益，建议降低至10%-15%")

        logger.info("[portfolio_analysis] result: risk=%s", risk_level)

        return {
            "risk_level": risk_level,
            "assessment": assessment,
            "normalized_ratios": normalized,
            "note": note,
            "suggestions": suggestions,
            "risk_warning": "以上分析仅供参考，不构成投资建议。实际投资决策请咨询专业投资顾问。",
            "source": "simulation",
            "disclaimer": "以上资产配置分析基于简化模型，不构成投资建议。",
        }
