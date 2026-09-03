"""从 PostgreSQL 查询用户财务数据的 Tool。"""
from decimal import Decimal

from app.db.database import SessionLocal
from app.db.models import FinancialAsset, FinancialHolding, FinancialCashflow, FinancialGoal
from app.services.tools.base_tool import BaseTool, ToolParam


def _to_decimal(value) -> Decimal:
    """将输入安全转换为 Decimal（用于金额汇总，消除浮点累加误差）。"""
    try:
        return Decimal(str(value))
    except Exception:
        return Decimal("0")


class FinancialDataTool(BaseTool):
    @property
    def name(self) -> str:
        return "query_financial_data"

    @property
    def description(self) -> str:
        return "查询当前用户的资产、持仓、收支和财务目标，用于生成财务分析。"

    @property
    def params(self) -> list[ToolParam]:
        return [ToolParam("data_types", "string", "查询类型，逗号分隔：assets,holdings,cashflows,goals")]

    def execute(self, user_id: int | None = None, data_types: str = "assets,holdings,cashflows,goals", **kwargs) -> dict:
        if not user_id:
            return {"error": "缺少用户上下文", "error_code": "MISSING_USER_ID"}
        requested = {x.strip().lower() for x in data_types.split(",") if x.strip()}
        allowed = {"assets", "holdings", "cashflows", "goals"}
        unknown = requested - allowed
        if unknown:
            return {"error": f"不支持的查询类型: {', '.join(sorted(unknown))}", "error_code": "INVALID_DATA_TYPE"}
        db = SessionLocal()
        try:
            result = {}
            assets_raw = []
            holdings_raw = []
            cashflows_raw = []
            goals_raw = []
            if "assets" in requested:
                assets_raw = [{"name": x.name, "type": x.asset_type, "amount": x.amount} for x in db.query(FinancialAsset).filter_by(user_id_fk=user_id).all()]
                result["assets"] = assets_raw
            if "holdings" in requested:
                holdings_raw = [{"name": x.name, "quantity": x.quantity, "market_value": x.market_value, "risk_level": x.risk_level} for x in db.query(FinancialHolding).filter_by(user_id_fk=user_id).all()]
                result["holdings"] = holdings_raw
            if "cashflows" in requested:
                cashflows_raw = [{"category": x.category, "amount": x.amount, "type": x.flow_type} for x in db.query(FinancialCashflow).filter_by(user_id_fk=user_id).all()]
                result["cashflows"] = cashflows_raw
            if "goals" in requested:
                goals_raw = [{"name": x.name, "target_amount": x.target_amount, "current_amount": x.current_amount, "status": x.status} for x in db.query(FinancialGoal).filter_by(user_id_fk=user_id).all()]
                result["goals"] = goals_raw

            # 用 Decimal 累加原始值，消除浮点累加误差
            assets_total = sum((_to_decimal(x.get("amount")) for x in assets_raw), Decimal("0"))
            holdings_total = sum((_to_decimal(x.get("market_value")) for x in holdings_raw), Decimal("0"))
            income_total = sum((_to_decimal(x.get("amount")) for x in cashflows_raw if x.get("type") == "income"), Decimal("0"))
            expense_total = sum((_to_decimal(x.get("amount")) for x in cashflows_raw if x.get("type") == "expense"), Decimal("0"))
            result["summary"] = {
                "total_assets": float((assets_total + holdings_total).quantize(Decimal("0.01"))),
                "asset_amount": float(assets_total.quantize(Decimal("0.01"))),
                "holdings_market_value": float(holdings_total.quantize(Decimal("0.01"))),
                "income": float(income_total.quantize(Decimal("0.01"))),
                "expense": float(expense_total.quantize(Decimal("0.01"))),
                "net_cashflow": float((income_total - expense_total).quantize(Decimal("0.01"))),
            }

            # 明细金额 Decimal -> float，供 JSON 序列化（单条记录，无累加误差）
            for x in result.get("assets", []):
                x["amount"] = float(x["amount"] or 0)
            for x in result.get("holdings", []):
                x["market_value"] = float(x["market_value"] or 0)
            for x in result.get("cashflows", []):
                x["amount"] = float(x["amount"] or 0)
            for x in result.get("goals", []):
                x["target_amount"] = float(x["target_amount"] or 0)
                x["current_amount"] = float(x["current_amount"] or 0)

            return {"user_id": user_id, "data": result, "source": "postgresql"}
        finally:
            db.close()
