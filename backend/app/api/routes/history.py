from fastapi import APIRouter, Depends
from app.db.database import SessionLocal
from app.db.models import ChatHistory, User
from app.core.security import get_current_user
from app.schemas.chat import HistoryOut


router = APIRouter()


@router.get("/history", response_model=list[HistoryOut])
def get_history(current_user: User = Depends(get_current_user)):
    db = SessionLocal()
    try:
        records = (
            db.query(ChatHistory)
            .filter(ChatHistory.user_id_fk == current_user.id)
            .order_by(ChatHistory.created_at.desc())
            .all()
        )
        return records
    finally:
        db.close()