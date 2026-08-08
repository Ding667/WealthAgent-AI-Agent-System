"""知识库查询工具：让 Agent 可以主动搜索向量知识库。"""
from app.services.vector_service import similarity_search, rerank_by_diversity
from app.core.logger import get_logger
from app.services.tools.base_tool import BaseTool, ToolParam

logger = get_logger(__name__)


class KnowledgeTool(BaseTool):

    @property
    def name(self) -> str:
        return "knowledge_search"

    @property
    def description(self) -> str:
        return "搜索知识库中的专业知识，获取概念解释、投资分析方法、资产配置策略等。当用户咨询金融概念、投资方法、理财规划等专业问题时使用。"

    @property
    def params(self) -> list[ToolParam]:
        return [
            ToolParam("query", "string", "搜索关键词或问题，如 什么是ETF、PE估值方法、资产配置策略", required=True),
            ToolParam("user_id", "integer", "用户ID（由系统自动填充）"),
        ]

    def execute(self, query: str = None, user_id: int = None, **kwargs) -> dict:
        if not query:
            return {"found": False, "message": "请提供搜索关键词"}

        logger.info("[knowledge_tool] query: %s user_id=%s", query, user_id)

        try:
            raw_results = similarity_search(
                user_id=user_id or 0,
                query=query,
                top_k=8,
            )
            results = rerank_by_diversity(raw_results, top_k=5)

            if not results:
                return {"found": False, "message": "知识库中暂无相关内容"}

            formatted = []
            for r in results:
                formatted.append({
                    "score": round(r["score"], 3),
                    "content": r["content"],
                    "category": r.get("metadata", {}).get("category", "未知"),
                })

            logger.info("[knowledge_tool] found %d results", len(formatted))
            return {"found": True, "results": formatted, "count": len(formatted)}
        except Exception as e:
            logger.error("[knowledge_tool] search failed: %s", e)
            return {"found": False, "message": f"知识库搜索失败: {e}"}