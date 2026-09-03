"""向量检索服务：语义搜索用户知识库。

Phase 10-30 修复 (P0-2):
    使用 pgvector <=> 运算符替代 Python 内存扫描，利用 IVFFlat 索引加速。
    旧版 _cosine_similarity 保留作为回退（没有 pgvector 的测试环境）。
"""
import math

from app.db.database import SessionLocal
from app.services.embedding_service import create_embedding
from app.core.logger import get_logger

logger = get_logger(__name__)

# 是否使用 pgvector 原生查询（False 时回退到 Python 内存扫描）
# 注：当前数据库使用 double precision[] 存储向量，pgvector 扩展未安装，
# 因此关闭 pgvector 路径，直接走 Python 余弦相似度路径。
_USE_PGVECTOR = False


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    """计算两个向量的余弦相似度。

    由于 embedding_service 输出 L2 归一化向量，cos(a,b) = dot(a,b)。
    此处显式计算 dot/(||a||*||b||) 以兼容非归一化场景。

    Args:
        a, b: 等长浮点数列表

    Returns:
        [-1.0, 1.0] 区间的相似度分数，越接近 1 越相似
    """
    if len(a) != len(b):
        return 0.0
    dot = 0.0
    norm_a = 0.0
    norm_b = 0.0
    for x, y in zip(a, b):
        dot += x * y
        norm_a += x * x
        norm_b += y * y
    denom = math.sqrt(norm_a) * math.sqrt(norm_b)
    if denom == 0:
        return 0.0
    return dot / denom


def similarity_search(
    user_id: int,
    query: str,
    top_k: int = 8,
) -> list[dict]:
    """对用户知识库执行语义搜索。

    Phase 10-30 (P0-2): 优先使用 pgvector <=> 运算符查询，
    失败时回退到 Python 内存扫描（兼容无 pgvector 环境）。

    Phase 10-35: top_k 默认 8（增加候选），返回 metadata，
    结果按 score 降序并去重。

    Args:
        user_id: 当前用户 ID（仅搜索该用户自己的文档）
        query:   自然语言查询
        top_k:   返回结果数量，默认 8

    Returns:
        [{"content": "...", "score": 0.92, "document_id": 1, "chunk_id": 3,
          "metadata": {"category": "...", "source": "...", "importance": "..."}}, ...]
    """
    # Avoid loading an embedding model when this user has no knowledge chunks.
    # This path is common for a fresh install and must stay fast for chat.
    from app.services.document_service import get_user_chunks
    existing_chunks = get_user_chunks(user_id)
    if not existing_chunks:
        logger.info("[vector] no chunks found for user_id=%d", user_id)
        return []

    # 1. 编码查询
    logger.info("[vector] encoding query: %s", query[:60])
    query_vec = create_embedding(query)

    # 2. 尝试 pgvector 原生查询
    if _USE_PGVECTOR:
        try:
            return _pgvector_search(user_id, query_vec, top_k)
        except Exception as e:
            logger.warning(
                "[vector] pgvector search failed (fallback to Python): %s", e
            )

    # 3. 回退：Python 内存扫描
    return _python_bruteforce_search(user_id, query_vec, top_k, chunks=existing_chunks)


# ---------------------------------------------------------------------------
# pgvector 原生查询（生产路径）
# ---------------------------------------------------------------------------
def _pgvector_search(user_id: int, query_vec: list[float], top_k: int) -> list[dict]:
    """使用 pgvector <=> 运算符执行向量相似度搜索。

    <=> 返回余弦距离 (1 - cosine_similarity)，越小越相似。
    我们取 1 - distance 作为 score，保持与旧接口兼容。
    """
    from sqlalchemy import text

    # 将 Python list 转为 pgvector 兼容格式 '[1.0, 2.0, ...]'
    vec_str = "[" + ",".join(str(v) for v in query_vec) + "]"

    db = SessionLocal()
    try:
        result = db.execute(
            text("""
                SELECT
                    dc.id,
                    dc.content,
                    dc.document_id_fk,
                    d.filename AS document_name,
                    ROUND((1 - (dc.embedding::vector <=> :vec::vector))::numeric, 6) AS score
                FROM document_chunks dc
                JOIN documents d ON dc.document_id_fk = d.id
                WHERE d.user_id_fk = :user_id
                  AND d.status = 'active'
                  AND dc.embedding IS NOT NULL
                ORDER BY dc.embedding::vector <=> :vec::vector
                LIMIT :k
            """),
            {"vec": vec_str, "user_id": user_id, "k": top_k},
        )

        rows = result.fetchall()
        logger.info(
            "[vector] pgvector search: %d results for user_id=%d",
            len(rows), user_id,
        )

        return [
            {
                "content": row.content,
                "score": float(row.score),
                "document_id": row.document_id_fk,
                "chunk_id": row.id,
                "document_name": row.document_name or "",
                "metadata": {},
            }
            for row in rows
        ]
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Python 内存扫描（回退路径）
# ---------------------------------------------------------------------------
def _python_bruteforce_search(user_id: int, query_vec: list[float], top_k: int, chunks=None) -> list[dict]:
    """Python 内存暴力搜索（pgvector 不可用时的回退方案）。

    注意：此路径 O(N) 内存 + O(N*d) 计算，大数据量时性能差。
    """
    if chunks is None:
        from app.services.document_service import get_user_chunks
        chunks = get_user_chunks(user_id)
    if not chunks:
        logger.info("[vector] no chunks found for user_id=%d", user_id)
        return []

    logger.info(
        "[vector] fallback: computing similarity over %d chunks for user_id=%d",
        len(chunks), user_id,
    )

    scored = []
    for c in chunks:
        if c.embedding is None or len(c.embedding) == 0:
            continue
        score = _cosine_similarity(query_vec, c.embedding)
        doc_name = c.document.filename if c.document else ""
        scored.append({
            "content": c.content,
            "score": round(score, 6),
            "document_id": c.document_id_fk,
            "chunk_id": c.id,
            "document_name": doc_name,
            "metadata": {},
        })

    scored.sort(key=lambda x: x["score"], reverse=True)
    top = scored[:top_k]

    logger.info(
        "[vector] fallback complete: top_k=%d, max_score=%.4f",
        len(top), top[0]["score"] if top else 0.0,
    )
    return top


def rerank_by_diversity(results: list[dict], top_k: int = 5) -> list[dict]:
    """对检索结果进行多样性重排序。

    避免返回多个内容高度相似的 chunk（如同一文档的相邻段落），
    优先保留高分 + 不同来源的结果。

    策略：
        1. 按 score 降序排列
        2. 遍历结果，每个 document_id 最多保留 2 个 chunk
        3. 按 category 多样性补充

    Args:
        results: similarity_search 返回的原始结果列表
        top_k: 最终返回数量

    Returns:
        重排序后的结果列表
    """
    if not results:
        return results

    document_count = {}
    category_count = {}
    selected = []

    for item in results:
        doc_id = item.get("document_id", 0)
        meta = item.get("metadata", {}) or {}
        category = meta.get("category", "unknown")

        # 每个文档最多保留 2 个 chunk
        if document_count.get(doc_id, 0) >= 2:
            continue
        # 每个类别最多保留 3 个 chunk
        if category_count.get(category, 0) >= 3:
            continue

        selected.append(item)
        document_count[doc_id] = document_count.get(doc_id, 0) + 1
        category_count[category] = category_count.get(category, 0) + 1

        if len(selected) >= top_k:
            break

    return selected
