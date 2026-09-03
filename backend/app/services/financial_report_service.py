"""结构化财务分析报告生成与持久化。"""
import json
from decimal import Decimal

from app.db.database import SessionLocal
from app.db.models import FinancialAnalysisReport
from app.services.tools.execution_kernel import tool_execution_kernel
from app.services.tools.execution_context import ExecutionContext
from app.services.rag_service import build_context
from app.services.trace_service import create_trace, add_trace_step, finish_trace
from app.core.logger import get_logger

logger = get_logger(__name__)


def _to_decimal(value) -> Decimal:
    """将输入安全转换为 Decimal（用于金额汇总，消除浮点累加误差）。"""
    try:
        return Decimal(str(value))
    except Exception:
        return Decimal("0")


def _format_money(value) -> str:
    """将金额格式化为简洁字符串（整数省略小数，非整数保留两位）。"""
    try:
        d = _to_decimal(value).quantize(Decimal("0.01"))
    except Exception:
        d = Decimal("0.00")
    return str(int(d)) if d == d.to_integral_value() else f"{d}"


def _fallback_report_markdown(data: dict, totals: dict) -> str:
    """LLM 不可用时的确定性 Markdown 兜底，仍严格基于真实数据，不虚构数字。"""
    income = _to_decimal(totals.get("income"))
    expense = _to_decimal(totals.get("expense"))
    total_assets = _to_decimal(totals.get("total_assets"))
    holdings = data.get("holdings", [])
    goals = data.get("goals", [])

    parts = [
        "## 收入分析",
        f"当前统计总收入为 {_format_money(income)} 元。",
        "## 支出分析",
        f"当前统计总支出为 {_format_money(expense)} 元。",
        "## 消费习惯",
    ]
    if income > 0:
        ratio = (expense / income).quantize(Decimal("0.00"))
        parts.append(f"支出占收入比例约为 {ratio}（支出/收入）。")
    else:
        parts.append("暂无收入数据，无法计算支出收入比。")
    parts.append("## 资产变化")
    parts.append(f"当前总资产（含持仓市值）约为 {_format_money(total_assets)} 元。")
    if holdings:
        parts.append(f"共持有 {len(holdings)} 项持仓。")
    parts.append("## 风险提示")
    risk_levels = [str(h.get("risk_level")) for h in holdings if h.get("risk_level")]
    parts.append(f"持仓中标注的风险等级包括：{'、'.join(risk_levels)}。" if risk_levels else "暂无持仓风险等级数据。")
    parts.append("## 优化建议")
    parts.append("保持应急现金储备并定期复盘资产配置。" + (f"当前有 {len(goals)} 个财务目标，建议结合目标期限设定资金安排。" if goals else ""))
    return "\n\n".join(parts)


def _generate_report_markdown(data: dict, totals: dict) -> str:
    """基于真实收支/消费/资产数据调用 LLM 生成自然语言 Markdown 正文；失败降级为确定性 Markdown。"""
    from app.services.deepseek import chat_with_deepseek, is_deepseek_configured

    fallback = _fallback_report_markdown(data, totals)
    if not is_deepseek_configured():
        return fallback

    summary_payload = {
        "总收入": _format_money(totals.get("income")),
        "总支出": _format_money(totals.get("expense")),
        "净现金流": _format_money(totals.get("net")),
        "总资产(含持仓市值)": _format_money(totals.get("total_assets")),
        "资产明细": data.get("assets", []),
        "持仓明细": data.get("holdings", []),
        "收支明细": data.get("cashflows", []),
        "财务目标": data.get("goals", []),
    }
    system = (
        "你是资深理财顾问。请基于用户真实财务数据，用简体中文生成一份财务分析报告正文（Markdown 格式）。"
        "必须依次包含以下二级标题小节：## 收入分析、## 支出分析、## 消费习惯、## 资产变化、## 风险提示、## 优化建议。"
        "内容必须与给定数据一致，不得虚构未提供的数字；数据不足时据实说明。"
        "结尾附一句：以上分析基于用户录入数据，仅供参考，不构成投资建议。"
    )
    try:
        content, usage = chat_with_deepseek(messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": "用户财务数据（JSON）：\n" + json.dumps(summary_payload, ensure_ascii=False)},
        ])
        if usage.get("fallback"):
            return fallback
        text = (content or "").strip()
        return text if text else fallback
    except Exception as e:
        logger.warning("[financial_report] markdown generation failed, using deterministic fallback: %s", e)
        return fallback


def generate_financial_report(user_id: int, query: str = "财务状况分析", trace_id: int | None = None) -> dict:
    own_trace = trace_id is None
    if own_trace:
        trace_id = create_trace(user_id=user_id, query=query, mode="financial_report")
    data_result = tool_execution_kernel.execute(
        "query_financial_data", {"data_types": "assets,holdings,cashflows,goals"},
        context=ExecutionContext(user_id=user_id, trace_id=trace_id, mode="financial_report"),
    )
    data = data_result.get("data", {}) if isinstance(data_result, dict) else {}
    # Tool 的输入、输出、耗时和状态由 ToolExecutionKernel 统一写入 Trace。
    rag = build_context(user_id=user_id, query=query)
    if trace_id:
        add_trace_step(trace_id, "rag", step_name="RAG检索", output_data={"chunks": len(rag.get("knowledge_context", []))})
    assets = data.get("assets", [])
    holdings = data.get("holdings", [])
    cashflows = data.get("cashflows", [])
    goals = data.get("goals", [])
    total_assets = sum((_to_decimal(x.get("amount")) for x in assets), Decimal("0"))
    total_holdings = sum((_to_decimal(x.get("market_value")) for x in holdings), Decimal("0"))
    income = sum((_to_decimal(x.get("amount")) for x in cashflows if x.get("type") == "income"), Decimal("0"))
    expense = sum((_to_decimal(x.get("amount")) for x in cashflows if x.get("type") == "expense"), Decimal("0"))
    total_net = (total_assets + total_holdings).quantize(Decimal("0.01"))
    net_cashflow = (income - expense).quantize(Decimal("0.01"))
    totals = {
        "total_assets": total_net,
        "income": income,
        "expense": expense,
        "net": net_cashflow,
    }
    # E2: 报告正文交由 LLM 基于真实数据生成 Markdown；失败降级为确定性兜底。
    markdown = _generate_report_markdown(data, totals)
    report = {
        "financial_overview": {"total_assets": float(total_net), "net_cashflow": float(net_cashflow)},
        "asset_analysis": {"assets": assets, "total_assets": float(total_assets.quantize(Decimal("0.01")))},
        "cashflow_analysis": {"income": float(income.quantize(Decimal("0.01"))), "expense": float(expense.quantize(Decimal("0.01"))), "net": float(net_cashflow)},
        "risk_analysis": {"holdings_count": len(holdings), "risk_levels": [x.get("risk_level") for x in holdings if x.get("risk_level")]},
        "portfolio_analysis": {"holdings": holdings, "total_market_value": float(total_holdings.quantize(Decimal("0.01")))},
        "financial_goals": goals,
        "knowledge_sources": [
            {"content": x.get("content", "")[:300], "score": x.get("score", 0),
             "document_name": x.get("document_name", "")}
            for x in rag.get("knowledge_context", [])[:5]
        ],
        "recommendations": ["保持应急现金储备并定期复盘资产配置。"],
        "risk_warning": "以上报告基于用户录入数据，仅供参考，不构成投资建议。",
        "summary": {
            "total_assets": float(total_net),
            "income": float(income.quantize(Decimal("0.01"))),
            "expense": float(expense.quantize(Decimal("0.01"))),
            "net_cashflow": float(net_cashflow),
            "holdings_count": len(holdings),
            "goals_count": len(goals),
        },
        "markdown": markdown,
    }
    db = SessionLocal()
    try:
        row = FinancialAnalysisReport(user_id_fk=user_id, query=query, report_json=report)
        db.add(row); db.commit(); db.refresh(row)
        result = {"report_id": row.id, "query": query, "created_at": row.created_at.isoformat(), "trace_id": trace_id, **report}
        if trace_id:
            add_trace_step(trace_id, "generation", step_name="财务报告生成", output_data={"report_id": row.id, "sections": list(report.keys())})
            if own_trace:
                finish_trace(trace_id, status="success")
        return result
    finally:
        db.close()


def list_financial_reports(user_id: int, limit: int = 20) -> list[dict]:
    db = SessionLocal()
    try:
        rows = db.query(FinancialAnalysisReport).filter_by(user_id_fk=user_id).order_by(FinancialAnalysisReport.created_at.desc()).limit(limit).all()
        return [{"report_id": x.id, "query": x.query, "created_at": x.created_at.isoformat(), **(x.report_json or {})} for x in rows]
    finally:
        db.close()
