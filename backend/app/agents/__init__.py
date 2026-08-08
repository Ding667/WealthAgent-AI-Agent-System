"""Multi-Agent 系统：专业化 Agent 协作体系。

Phase 10-19: ManagerAgent 智能路由 → ResearchAgent / RiskAgent / AdvisorAgent

架构:
    User Query
         │
    ManagerAgent (智能路由)
         │
         ├── ResearchAgent  (基金查询 + RAG 搜索)
         ├── RiskAgent      (风险分析 + 回撤 + 波动率)
         └── AdvisorAgent   (综合投资建议)

每个 Agent 自动集成 Trace / Evaluation / Reflection。
"""

from app.agents.base_agent import BaseAgent
from app.agents.research_agent import ResearchAgent
from app.agents.risk_agent import RiskAgent
from app.agents.advisor_agent import AdvisorAgent
from app.agents.manager_agent import ManagerAgent

__all__ = [
    "BaseAgent",
    "ResearchAgent",
    "RiskAgent",
    "AdvisorAgent",
    "ManagerAgent",
]
