"""RAG 上下文构建服务：融合 Memory + 知识库检索。

为 chat/chat_stream 提供统一的上下文注入接口。
Phase 10-35: 增加多样性重排序 + 动态score阈值。
"""
import time

from app.services.memory_service import get_memories
from app.services.vector_service import similarity_search, rerank_by_diversity
from app.core.logger import get_logger
from app.services.system_log_service import record_system_log

logger = get_logger(__name__)


def build_context(user_id: int, query: str, *, request_id: str | None = None,
                  trace_id: int | None = None, session_id: int | None = None,
                  tenant_id: int | None = None) -> dict:
    """构建 RAG 上下文：同时获取用户长期记忆和知识库相关内容。

    流程：
        query
         ├── memory_service.get_memories(user_id)
         │      → 用户长期记忆列表
         │
         └── vector_service.similarity_search(user_id, query, top_k=8)
                → 知识库 Top-8 chunks
                → rerank_by_diversity 去重
                → 动态 score 阈值过滤

    Args:
        user_id: 当前用户 ID（记忆 + 知识库均限定该用户）
        query:   当前用户问题

    Returns:
        {
            "memory_context": [ ... ],
            "knowledge_context": [ ... ],
        }
    """
    started = time.perf_counter()
    try:
        # ---- 1. 获取用户长期记忆 ----
        memory_records = get_memories(user_id)
        memory_context = []
        if memory_records:
            memory_context = [f"[{m.memory_type}] {m.content}" for m in memory_records]
        logger.info("[rag] memory_context: %d items for user_id=%d", len(memory_context), user_id)

        # ---- 2. 向量语义搜索知识库（扩大召回 + 重排序） ----
        raw_results = similarity_search(user_id=user_id, query=query, top_k=8)
        knowledge_results = rerank_by_diversity(raw_results, top_k=5)
        logger.info("[rag] knowledge_context: %d/%d chunks after rerank for user_id=%d",
                    len(knowledge_results), len(raw_results), user_id)
        record_system_log(
            category="rag", event_code="rag.search.completed", message="RAG 检索完成",
            status="success", severity="info",
            detail={"memory_count": len(memory_context), "raw_chunk_count": len(raw_results),
                    "result_chunk_count": len(knowledge_results), "query_length": len(query or "")},
            actor_user_id=user_id, tenant_id=tenant_id, resource_type="knowledge_search",
            request_id=request_id, trace_id=trace_id, session_id=session_id,
            duration_ms=int((time.perf_counter() - started) * 1000),
        )
        return {"memory_context": memory_context, "knowledge_context": knowledge_results}
    except Exception as exc:
        record_system_log(
            category="rag", event_code="rag.search.failed", message="RAG 检索失败",
            status="failed", severity="error",
            detail={"query_length": len(query or ""), "error_summary": str(exc)[:300]},
            actor_user_id=user_id, tenant_id=tenant_id, resource_type="knowledge_search",
            request_id=request_id, trace_id=trace_id, session_id=session_id,
            duration_ms=int((time.perf_counter() - started) * 1000), error_code=type(exc).__name__,
        )
        raise
