"""基金风险分析工具。"""
from app.services.tools.base_tool import BaseTool, ToolParam
from app.core.logger import get_logger

logger = get_logger(__name__)

RISK_DATABASE = {
    "新能源基金": {
        "fund_name": "新能源基金",
        "risk_level": "中高风险",
        "max_drawdown": "-28.5%",
        "volatility": "22.3%",
        "sharpe_ratio": 0.72,
        "beta": 1.35,
        "risk_summary": "该基金属于股票型基金，主要投资于新能源产业链（光伏、风电、储能）。行业波动较大，受政策面和原材料价格影响明显，适合风险承受能力较高的投资者。",
    },
    "债券基金": {
        "fund_name": "债券基金",
        "risk_level": "低风险",
        "max_drawdown": "-2.1%",
        "volatility": "3.5%",
        "sharpe_ratio": 1.25,
        "beta": 0.15,
        "risk_summary": "该基金主要投资于国债和高评级企业债，风险极低且收益稳定，适合保守型投资者作为资产配置的底仓。",
    },
    "沪深300指数基金": {
        "fund_name": "沪深300指数基金",
        "risk_level": "中风险",
        "max_drawdown": "-15.3%",
        "volatility": "16.8%",
        "sharpe_ratio": 0.58,
        "beta": 1.0,
        "risk_summary": "跟踪沪深300大盘蓝筹指数，波动与市场整体一致。适合长期定投，管理费用低。",
    },
    "混合基金": {
        "fund_name": "混合基金",
        "risk_level": "中风险",
        "max_drawdown": "-10.8%",
        "volatility": "11.2%",
        "sharpe_ratio": 0.85,
        "beta": 0.65,
        "risk_summary": "股债灵活配置型基金，在股票和债券之间动态调整仓位。风险适中，适合追求稳健增长的投资者。",
    },
}


class RiskTool(BaseTool):

    @property
    def name(self) -> str:
        return "analyze_risk"

    @property
    def description(self) -> str:
        return "分析指定基金的风险等级、最大回撤、波动率等风险指标"

    @property
    def params(self) -> list[ToolParam]:
        return [
            ToolParam("fund_name", "string", "要分析风险的基金名称", required=True),
        ]

    def execute(self, fund_name: str) -> dict:
        logger.info("[risk_tool] analyze: fund_name=%s", fund_name)
        if not fund_name:
            return {"found": False, "message": "请提供基金名称"}
        for key, info in RISK_DATABASE.items():
            if fund_name in key or key in fund_name:
                logger.info("[risk_tool] found: %s risk=%s", key, info["risk_level"])
                return {"found": True, "data": info, "source": "simulation", "disclaimer": "以上风险数据为模拟数据，仅供演示参考，不构成投资建议。"}
        logger.info("[risk_tool] no match for '%s'", fund_name)
        return {
            "found": False,
            "message": f"未找到「{fund_name}」的风险数据。已知基金：{', '.join(RISK_DATABASE.keys())}",
            "source": "simulation",
        }


# 向后兼容
def analyze_risk(fund_name: str) -> dict:
    return RiskTool().execute(fund_name=fund_name)
