"""个人投资风险分析工具：根据用户年龄、投资期限、风险偏好评估风险等级。"""
from app.services.tools.base_tool import BaseTool, ToolParam
from app.core.logger import get_logger

logger = get_logger(__name__)


class RiskAnalysisTool(BaseTool):

    @property
    def name(self) -> str:
        return "risk_analysis"

    @property
    def description(self) -> str:
        return "分析用户的个人投资风险 profile。根据年龄、投资期限和风险偏好，评估适合的风险等级（低/中/高）并给出配置建议。当用户描述自身投资情况、询问风险等级或投资建议时使用。"

    @property
    def params(self) -> list[ToolParam]:
        return [
            ToolParam("age", "integer", "用户年龄，如 25、30、45", required=True),
            ToolParam("investment_period", "integer", "投资期限（年），如 5、10、20", required=True),
            ToolParam("risk_preference", "string", "风险偏好：保守、稳健、积极", required=True),
        ]

    def execute(self, age: int = 0, investment_period: int = 0, risk_preference: str = "", **kwargs) -> dict:
        logger.info("[risk_analysis] age=%s period=%s pref=%s", age, investment_period, risk_preference)

        if not age or not investment_period or not risk_preference:
            return {"error": "请提供完整参数：年龄、投资期限、风险偏好"}

        pref = risk_preference.strip()
        if pref not in ("保守", "稳健", "积极"):
            return {"error": f"风险偏好必须是：保守、稳健、积极，当前值：{pref}"}

        # ---- 风险评分算法 ----
        score = 0

        # 年龄评分（越年轻可承受越高风险）
        if age < 30:
            score += 30
        elif age < 40:
            score += 25
        elif age < 50:
            score += 15
        elif age < 60:
            score += 8
        else:
            score += 2

        # 投资期限评分（越长可承受越高风险）
        if investment_period >= 20:
            score += 30
        elif investment_period >= 10:
            score += 25
        elif investment_period >= 5:
            score += 18
        elif investment_period >= 3:
            score += 10
        else:
            score += 3

        # 风险偏好评分
        pref_score = {"保守": 10, "稳健": 25, "积极": 40}
        score += pref_score.get(pref, 20)

        # ---- 风险等级判定 ----
        if score >= 80:
            risk_level = "高风险"
            suggested_allocation = {"股票": "60%-80%", "债券": "10%-20%", "现金": "5%-10%"}
            suggestion = "建议以股票型基金和指数基金为主，可适当配置成长型资产。短期波动较大，需有心理准备。"
        elif score >= 55:
            risk_level = "中风险"
            suggested_allocation = {"股票": "30%-50%", "债券": "30%-40%", "现金": "10%-20%"}
            suggestion = "建议均衡配置股债比例，以混合型基金和债券基金为主，兼顾增长与稳健。"
        else:
            risk_level = "低风险"
            suggested_allocation = {"股票": "0%-20%", "债券": "50%-70%", "现金": "20%-30%"}
            suggestion = "建议以债券基金和货币基金为主，追求资金安全和稳定收益。"

        logger.info("[risk_analysis] result: score=%d level=%s", score, risk_level)

        return {
            "risk_level": risk_level,
            "risk_score": score,
            "user_profile": {
                "age": age,
                "investment_period": investment_period,
                "risk_preference": pref,
            },
            "suggested_allocation": suggested_allocation,
            "suggestion": suggestion,
            "risk_warning": "以上风险评级仅供参考，实际投资需结合个人财务状况和市场环境综合判断。",
            "source": "simulation",
            "disclaimer": "以上风险分析基于简化模型，不构成投资建议。实际投资决策请咨询专业投资顾问。",
        }
