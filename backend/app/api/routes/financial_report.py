from fastapi import APIRouter, Depends
from app.db.models import User
from app.core.security import get_current_user
from app.services.financial_report_service import generate_financial_report, list_financial_reports

router = APIRouter()


@router.post("/financial-reports")
def create_financial_report(query: str = "财务状况分析", current_user: User = Depends(get_current_user)):
    return generate_financial_report(current_user.id, query)


@router.get("/financial-reports")
def get_financial_reports(current_user: User = Depends(get_current_user)):
    return {"reports": list_financial_reports(current_user.id)}
