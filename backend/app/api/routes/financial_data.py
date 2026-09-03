"""用户端财务数据只读接口。

为「财富仪表盘」提供当前用户的资产、持仓、收支与财务目标汇总，
复用 FinancialDataTool 的查询逻辑，避免重复实现。
"""
from fastapi import APIRouter, Depends

from app.db.models import User
from app.core.security import get_current_user
from app.services.tools.financial_data_tool import FinancialDataTool

router = APIRouter()


@router.get("/financial-data")
def get_financial_data(current_user: User = Depends(get_current_user)):
    """返回当前用户的财务数据快照（assets/holdings/cashflows/goals + summary）。"""
    tool = FinancialDataTool()
    return tool.execute(user_id=current_user.id, data_types="assets,holdings,cashflows,goals")
