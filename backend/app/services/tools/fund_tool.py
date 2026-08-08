"""基金信息查询工具。"""
from app.services.tools.base_tool import BaseTool, ToolParam
from app.core.logger import get_logger

logger = get_logger(__name__)

FUND_DATABASE = {
    "新能源基金": {
        "name": "新能源基金",
        "type": "股票型",
        "direction": "光伏、风电、储能、新能源汽车产业链",
        "risk_level": "中高风险",
        "management_fee": "1.5%",
        "fund_manager": "张经理",
        "net_value": 1.852,
    },
    "债券基金": {
        "name": "债券基金",
        "type": "债券型",
        "direction": "国债、企业债、可转债",
        "risk_level": "低风险",
        "management_fee": "0.5%",
        "fund_manager": "李经理",
        "net_value": 1.102,
    },
    "沪深300指数基金": {
        "name": "沪深300指数基金",
        "type": "指数型",
        "direction": "跟踪沪深300指数成分股",
        "risk_level": "中风险",
        "management_fee": "0.3%",
        "fund_manager": "王经理",
        "net_value": 1.450,
    },
    "混合基金": {
        "name": "混合基金",
        "type": "混合型",
        "direction": "股票 + 债券 灵活配置",
        "risk_level": "中风险",
        "management_fee": "1.0%",
        "fund_manager": "赵经理",
        "net_value": 1.320,
    },
}


class FundTool(BaseTool):

    @property
    def name(self) -> str:
        return "get_fund_info"

    @property
    def description(self) -> str:
        return "查询指定基金的基本信息，包括基金类型、投资方向、风险等级等"

    @property
    def params(self) -> list[ToolParam]:
        return [
            ToolParam("fund_name", "string", "基金名称，如 新能源基金、债券基金", required=True),
            ToolParam("fund_type", "string", "基金类型，如 股票型、债券型、混合型、指数型"),
        ]

    def execute(self, fund_name: str = None, fund_type: str = None) -> dict:
        logger.info("[fund_tool] query: name=%s type=%s", fund_name, fund_type)
        if not fund_name:
            return {"found": False, "message": "请提供基金名称"}
        matches = []
        for key, info in FUND_DATABASE.items():
            if fund_name in key or key in fund_name:
                if fund_type is None or info["type"] == fund_type:
                    matches.append(info)
        if matches:
            logger.info("[fund_tool] found %d match(es)", len(matches))
            return {"found": True, "data": matches if len(matches) > 1 else matches[0], "count": len(matches), "source": "simulation", "disclaimer": "以上基金数据为模拟数据，仅供演示参考，不构成投资建议。"}
        else:
            logger.info("[fund_tool] no match")
            return {"found": False, "message": f"未找到匹配「{fund_name}」的基金信息。已知基金：{', '.join(FUND_DATABASE.keys())}", "source": "simulation"}


# 向后兼容的模块级函数
def get_fund_info(fund_name: str = None, fund_type: str = None) -> dict:
    return FundTool().execute(fund_name=fund_name, fund_type=fund_type)
