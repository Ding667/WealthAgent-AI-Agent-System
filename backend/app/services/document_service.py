"""文档管理 service：上传、分块、embedding 生成、查询。"""
import re

from sqlalchemy.orm import joinedload

from app.db.database import SessionLocal
from app.db.models import Document, DocumentChunk
from app.services.embedding_service import batch_embedding
from app.core.logger import get_logger

logger = get_logger(__name__)

# 按段落分块的最小长度
CHUNK_MIN_LENGTH = 50


def _split_content(text: str) -> list[str]:
    """将文本按空行/段落分块，过滤过短的块。

    Args:
        text: 原始文本

    Returns:
        分块列表
    """
    # 按空行分割为段落
    paragraphs = re.split(r"\n\s*\n", text.strip())
    chunks = []
    for para in paragraphs:
        para = para.strip()
        if len(para) >= CHUNK_MIN_LENGTH:
            chunks.append(para)
    if not chunks and text.strip():
        chunks.append(text.strip())
    return chunks


def create_document(user_id: int, filename: str, content: str, file_type: str = "txt") -> Document:
    """上传文档：创建 Document 记录并按段落分块。

    Args:
        user_id: 用户 ID
        filename: 文件名
        content: 文件文本内容
        file_type: 文件类型，默认 txt

    Returns:
        创建好的 Document ORM 对象
    """
    db = SessionLocal()
    try:
        doc = Document(
            user_id_fk=user_id,
            filename=filename,
            file_type=file_type,
            status="active",
        )
        db.add(doc)
        db.flush()  # 获取 doc.id

        # 按段落分块
        chunks = _split_content(content)
        logger.info("[document] split into %d chunks for doc_id=%s", len(chunks), doc.id)

        # 批量生成 embedding 向量
        embeddings = batch_embedding(chunks) if chunks else []
        logger.info("[document] generated %d embeddings for doc_id=%s", len(embeddings), doc.id)

        # 保存 chunk + embedding
        for chunk_text, embedding in zip(chunks, embeddings):
            db.add(DocumentChunk(
                document_id_fk=doc.id,
                content=chunk_text,
                embedding=embedding,
            ))

        db.commit()
        db.refresh(doc)
        # 在 session 内触发 lazy load，避免 DetachedInstanceError
        _ = len(doc.chunks) if doc.chunks else 0
        return doc
    finally:
        db.close()


def get_documents(user_id: int) -> list[Document]:
    """查询用户的所有文档（按时间倒序）。

    Args:
        user_id: 用户 ID

    Returns:
        Document 列表（chunks 已预加载）
    """
    db = SessionLocal()
    try:
        docs = (
            db.query(Document)
            .filter(Document.user_id_fk == user_id)
            .order_by(Document.created_at.desc())
            .all()
        )
        # 在 session 内触发 lazy load，避免 DetachedInstanceError
        for d in docs:
            _ = len(d.chunks) if d.chunks else 0
        return docs
    finally:
        db.close()


def save_chunks(document_id: int, chunks: list[str]) -> list[DocumentChunk]:
    """保存文档分块（追加模式）。"""
    db = SessionLocal()
    try:
        records = []
        for chunk_text in chunks:
            c = DocumentChunk(
                document_id_fk=document_id,
                content=chunk_text,
            )
            db.add(c)
            records.append(c)
        db.commit()
        return records
    finally:
        db.close()


def get_user_chunks(user_id: int) -> list[DocumentChunk]:
    """查询当前用户所有文档的分块（含 embedding 向量），用于向量检索。

    通过 JOIN documents 表过滤 user_id，禁止跨用户检索。

    Args:
        user_id: 当前用户 ID

    Returns:
        DocumentChunk 列表，每个 chunk 的 embedding 属性已加载
    """
    db = SessionLocal()
    try:
        chunks = (
            db.query(DocumentChunk)
            .options(joinedload(DocumentChunk.document))
            .join(Document, DocumentChunk.document_id_fk == Document.id)
            .filter(Document.user_id_fk == user_id)
            .all()
        )
        return chunks
    finally:
        db.close()
