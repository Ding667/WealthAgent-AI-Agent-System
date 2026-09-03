"""从聊天文本提取、确认并保存用户财务数据。"""
import re
import json
from datetime import datetime
from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, Field, ValidationError

from app.db.database import SessionLocal
from app.db.models import (
    FinancialAsset, FinancialHolding, FinancialCashflow, FinancialGoal,
    FinancialDataCapture,
)
from app.core.logger import get_logger

logger = get_logger(__name__)


class FinancialRecord(BaseModel):
    type: Literal["asset", "holding", "cashflow", "goal"]
    name: str = Field(min_length=1, max_length=255)
    amount: Decimal | None = Field(default=None, ge=0)
    quantity: float | None = Field(default=None, ge=0)
    asset_type: str | None = None
    market_value: Decimal | None = Field(default=None, ge=0)
    flow_type: Literal["income", "expense"] | None = None
    target_amount: Decimal | None = Field(default=None, ge=0)
    current_amount: Decimal = Field(default=Decimal("0"), ge=0)
    target_date: str | None = None


def _number(text: str) -> Decimal:
    text = text.replace(",", "")
    if text.endswith("万"):
        return Decimal(text[:-1]) * Decimal("10000")
    if text.endswith("亿"):
        return Decimal(text[:-1]) * Decimal("100000000")
    return Decimal(text)


def extract_financial_records(text: str) -> list[dict]:
    """轻量中文抽取器；LLM 不可用时也能稳定产出可校验数据。"""
    records: list[dict] = []
    for m in re.finditer(r"(?:有|资产(?:是|为)?|现金(?:有)?)[：:\s]*([\d,.]+(?:万|亿)?)(?:元)?", text):
        records.append({"type": "asset", "name": "现金", "asset_type": "cash", "amount": _number(m.group(1))})
    for m in re.finditer(r"(?:持有|买入|股票|基金)[：:\s]*([A-Za-z\u4e00-\u9fff]+)(?:[，,\s]*(\d+(?:\.\d+)?)\s*(?:股|份))?(?:[^\d]{0,12}(?:市值|价值)[：:\s]*([\d,.]+(?:万|亿)?))?", text):
        name, qty, value = m.group(1), m.group(2), m.group(3)
        if name not in {"资产", "现金"}:
            records.append({"type": "holding", "name": name, "quantity": float(qty or 0), "market_value": _number(value) if value else 0})
    for m in re.finditer(r"(?:月收入|每月收入|收入)[：:\s]*(?:为|是)?\s*([\d,.]+(?:万|亿)?)(?:元)?", text):
        records.append({"type": "cashflow", "name": "月收入", "category": "salary", "amount": _number(m.group(1)), "flow_type": "income"})
    for m in re.finditer(r"(?:工资|薪资)[：:\s]*(?:为|是)?\s*([\d,.]+(?:万|亿)?)(?:元)?", text):
        records.append({"type": "cashflow", "name": "工资收入", "category": "salary", "amount": _number(m.group(1)), "flow_type": "income"})
    for m in re.finditer(r"(?:月支出|每月支出|支出|开销)[：:\s]*(?:为|是)?\s*([\d,.]+(?:万|亿)?)(?:元)?", text):
        records.append({"type": "cashflow", "name": "月支出", "category": "living", "amount": _number(m.group(1)), "flow_type": "expense"})
    for m in re.finditer(r"(?:目标|计划)[：:\s]*([^，。；;\n]{1,30}?)(?:[，,\s]*)([\d,.]+(?:万|亿)?)(?:元)?", text):
        records.append({"type": "goal", "name": m.group(1).strip(), "target_amount": _number(m.group(2))})
    valid = []
    for record in records:
        try:
            item = FinancialRecord.model_validate(record) if hasattr(FinancialRecord, "model_validate") else FinancialRecord.parse_obj(record)
            valid.append(item.model_dump() if hasattr(item, "model_dump") else item.dict())
        except ValidationError:
            continue
    return valid


def extract_financial_records_llm(text: str) -> list[dict]:
    """使用现有 DeepSeek 封装补充复杂表达；任何失败均返回空列表。"""
    try:
        from app.core.config import settings
        if not settings.DEEPSEEK_API_KEY:
            return []
        from app.services.deepseek import chat_with_deepseek
        prompt = (
            "从用户文本提取明确的个人财务数据，仅返回 JSON，不要解释。格式为 "
            '{"records":[{"type":"asset|holding|cashflow|goal","name":"...",'
            '"amount":null,"quantity":null,"asset_type":null,"market_value":null,'
            '"flow_type":"income|expense|null","target_amount":null,"current_amount":0,'
            '"target_date":null}]}。未知或不确定字段必须为 null，不要猜测；没有财务数据返回 records 空数组。\n文本：'
            + text
        )
        raw, _ = chat_with_deepseek(messages=[
            {"role": "system", "content": "你是严格的财务信息抽取器。"},
            {"role": "user", "content": prompt},
        ])
        cleaned = raw.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.I)
        payload = json.loads(cleaned)
        candidates = payload.get("records", []) if isinstance(payload, dict) else []
        valid: list[dict] = []
        for candidate in candidates if isinstance(candidates, list) else []:
            if not isinstance(candidate, dict):
                continue
            try:
                item = FinancialRecord.model_validate(candidate) if hasattr(FinancialRecord, "model_validate") else FinancialRecord.parse_obj(candidate)
                valid.append(item.model_dump() if hasattr(item, "model_dump") else item.dict())
            except (ValidationError, TypeError, ValueError):
                continue
        return valid
    except Exception as exc:  # LLM 是增强能力，不能影响聊天主流程
        logger.warning("[financial_capture] llm extraction fallback: %s", exc)
        return []


def extract_financial_records_hybrid(text: str) -> list[dict]:
    """规则优先，规则无法识别时才调用 LLM。"""
    records = extract_financial_records(text)
    if records:
        return records
    keywords = ("资产", "现金", "存款", "持有", "股票", "基金", "收入", "工资", "支出", "开销", "目标", "计划", "负债")
    if any(keyword in text for keyword in keywords):
        return extract_financial_records_llm(text)
    return []


def _to_decimal(value) -> Decimal:
    """将输入安全转换为 Decimal（用于写库，消除浮点误差）。"""
    try:
        return Decimal(str(value))
    except Exception:
        return Decimal("0")


def _records_to_jsonable(records: list[dict]) -> list[dict]:
    """将金额 Decimal 转 float，供 JSONB 存储（单条记录，无累加精度问题）。"""
    money_fields = ("amount", "market_value", "target_amount", "current_amount")
    out = []
    for r in records:
        item = dict(r)
        for k in money_fields:
            if item.get(k) is not None:
                item[k] = float(item[k])
        out.append(item)
    return out


def create_capture(user_id: int, records: list[dict]) -> dict:
    db = SessionLocal()
    try:
        row = FinancialDataCapture(user_id_fk=user_id, data_json={"records": _records_to_jsonable(records)}, status="pending")
        db.add(row); db.commit(); db.refresh(row)
        logger.info("[financial_capture] created capture=%s user=%s records=%d", row.id, user_id, len(records))
        return {"capture_id": row.id, "status": row.status, "records": records}
    finally:
        db.close()


def get_pending_capture(user_id: int) -> FinancialDataCapture | None:
    db = SessionLocal()
    try:
        return db.query(FinancialDataCapture).filter_by(user_id_fk=user_id, status="pending").order_by(FinancialDataCapture.id.desc()).first()
    finally:
        db.close()


def update_capture(user_id: int, records: list[dict]) -> dict | None:
    db = SessionLocal()
    try:
        row = db.query(FinancialDataCapture).filter_by(user_id_fk=user_id, status="pending").order_by(FinancialDataCapture.id.desc()).first()
        if not row: return None
        row.data_json = {"records": _records_to_jsonable(records)}; db.commit()
        return {"capture_id": row.id, "status": row.status, "records": records}
    finally: db.close()


def resolve_capture(user_id: int, action: str) -> dict | None:
    db = SessionLocal()
    try:
        row = db.query(FinancialDataCapture).filter_by(user_id_fk=user_id, status="pending").order_by(FinancialDataCapture.id.desc()).first()
        if not row: return None
        if action == "cancel":
            row.status = "cancelled"; db.commit(); logger.info("[financial_capture] cancelled capture=%s user=%s", row.id, user_id); return {"capture_id": row.id, "status": row.status, "records": row.data_json.get("records", [])}
        records = row.data_json.get("records", [])
        for item in records:
            typ = item.get("type")
            if typ == "asset": db.add(FinancialAsset(user_id_fk=user_id, name=item["name"], asset_type=item.get("asset_type") or "other", amount=_to_decimal(item.get("amount"))))
            elif typ == "holding": db.add(FinancialHolding(user_id_fk=user_id, name=item["name"], quantity=item.get("quantity") or 0, market_value=_to_decimal(item.get("market_value"))))
            elif typ == "cashflow": db.add(FinancialCashflow(user_id_fk=user_id, category=item.get("category") or item["name"], amount=_to_decimal(item.get("amount")), flow_type=item.get("flow_type") or "expense"))
            elif typ == "goal": db.add(FinancialGoal(user_id_fk=user_id, name=item["name"], target_amount=_to_decimal(item.get("target_amount")), current_amount=_to_decimal(item.get("current_amount"))))
        row.status = "confirmed"; db.commit(); logger.info("[financial_capture] confirmed capture=%s user=%s records=%d", row.id, user_id, len(records))
        return {"capture_id": row.id, "status": row.status, "records": records}
    finally: db.close()


def capture_hint_for_message(user_id: int, message: str) -> str | None:
    """分析完成后检测财务数据，返回"是否保存"提示；无数据或失败返回 None（降级为普通问答）。

    供流式 /chat/stream 与非流式 /chat 两链路复用，实现「先正常分析、回答末尾附保存提示」，
    不再因含金额输入而抢占正常分析。
    """
    try:
        captured = extract_financial_records_hybrid(message)
        if not captured:
            return None
        create_capture(user_id, captured)
        n = len(captured)
        return f"\n\n📌 检测到 {n} 条财务数据，是否保存？回复“确认”保存，或“取消”放弃。"
    except Exception as e:
        logger.warning("[financial_capture] capture hint failed: %s", e)
        return None
