"""企业知识库服务：文档上传、分块、向量化、删除。

Phase 10-24:
    - 支持 PDF / TXT / Markdown 文件解析
    - upload_document() → KnowledgeDocument + 底层 Document + DocumentChunks
    - split_document() → 智能分块
    - embedding() → 批量向量化（委托 embedding_service）
    - delete_document() → 级联删除知识条目 + 底层文档 + 分块

Phase 10-27:
    - create_document_pending() → 创建待处理记录 + AsyncTask
    - process_document_async() → Celery Worker 调用的处理管线
    - get_knowledge_stats() → 知识库统计（文档数/chunk数/embedding数）

架构：
    KnowledgeDocument  ← 管理层（name / file_path / chunk_count / processing_status）
          │
    Document           ← 向量检索层（供 vector_service / rag_service 使用）
          │
    DocumentChunk      ← 分块 + embedding 向量
"""

import io
import re
import traceback
from datetime import datetime
from typing import Optional

from app.db.database import SessionLocal
from app.db.models import KnowledgeDocument, Document, DocumentChunk, AsyncTask
from app.services.embedding_service import batch_embedding
from app.core.logger import get_logger

logger = get_logger(__name__)

# 分块配置（适配金融知识文档）
CHUNK_MIN_LENGTH = 80     # 分块最小字符数（过滤无意义短chunk）
CHUNK_MAX_LENGTH = 1200   # 单块最大字符数（金融概念需更多上下文）
CHUNK_OVERLAP = 150       # 相邻块重叠字符数（避免关键概念丢失）

# 异步处理配置
MAX_FILE_SIZE = 50 * 1024 * 1024  # 单文件最大 50MB


# ============================================================
# 文件类型解析
# ============================================================

def _parse_txt(raw: bytes) -> str:
    """解析 TXT 文本文件。"""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("gbk", errors="replace")


def _parse_md(raw: bytes) -> str:
    """解析 Markdown 文件：同 TXT，保留原始格式。"""
    return _parse_txt(raw)


def _parse_pdf(raw: bytes) -> str:
    """解析 PDF 文件：提取所有页面文本。

    使用 pypdf 逐页提取，页面间以双换行分隔。
    """
    import pypdf

    reader = pypdf.PdfReader(io.BytesIO(raw))
    pages_text = []
    for page in reader.pages:
        text = page.extract_text()
        if text and text.strip():
            pages_text.append(text.strip())
    return "\n\n".join(pages_text)


_PARSERS = {
    "txt": _parse_txt,
    "md": _parse_md,
    "pdf": _parse_pdf,
}


def parse_document(raw: bytes, file_type: str) -> str:
    """根据文件类型解析为纯文本。

    Args:
        raw: 文件原始字节
        file_type: 文件类型 (txt / md / pdf)

    Returns:
        解析后的纯文本字符串

    Raises:
        ValueError: 不支持的文件类型
    """
    file_type = file_type.lower()
    parser = _PARSERS.get(file_type)
    if parser is None:
        raise ValueError(f"不支持的文件类型: {file_type}，支持: txt, md, pdf")
    return parser(raw)


# ============================================================
# 智能分块
# ============================================================

def split_document(text: str, chunk_size: int = CHUNK_MAX_LENGTH,
                   overlap: int = CHUNK_OVERLAP) -> list[str]:
    """将文档文本智能分割为多个 chunk。

    策略：
        1. 先按空行分割为段落
        2. 段落 < chunk_size → 合并相邻段落直到接近 chunk_size
        3. 段落 > chunk_size → 按句子/句号二次分割，带 overlap
        4. 过滤掉过短的 chunk（< CHUNK_MIN_LENGTH）

    Args:
        text: 原始文本
        chunk_size: 每个 chunk 的目标最大长度
        overlap: 相邻 chunk 的重叠字符数

    Returns:
        分块文本列表
    """
    if not text or not text.strip():
        return []

    # 1. 按空行分割为段落
    paragraphs = re.split(r"\n\s*\n", text.strip())
    paragraphs = [p.strip() for p in paragraphs if p.strip()]

    if not paragraphs:
        return [text.strip()]

    # 2. 合并短段落 + 拆分长段落
    chunks = []
    buffer = ""
    for para in paragraphs:
        if len(buffer) + len(para) <= chunk_size:
            buffer = (buffer + "\n\n" + para).strip() if buffer else para
        else:
            if buffer:
                chunks.append(buffer)
            # 处理长段落：按句号分割
            if len(para) > chunk_size:
                sub_chunks = _split_long_paragraph(para, chunk_size, overlap)
                chunks.extend(sub_chunks)
            else:
                buffer = para
    if buffer:
        chunks.append(buffer)

    # 3. 过滤过短的 chunk
    result = [c for c in chunks if len(c) >= CHUNK_MIN_LENGTH]
    if not result and chunks:
        result = chunks  # 保留唯一的 chunk

    return result


def _split_long_paragraph(text: str, chunk_size: int, overlap: int) -> list[str]:
    """按句子分割过长段落，相邻块保留 overlap 字符重叠。"""
    # 按句号、问号、感叹号分割
    sentences = re.split(r"(?<=[。！？])", text)
    sentences = [s.strip() for s in sentences if s.strip()]

    if len(sentences) <= 1:
        # 无句子分隔符，按固定长度切
        result = []
        for i in range(0, len(text), chunk_size - overlap):
            chunk = text[i:i + chunk_size]
            if len(chunk) >= CHUNK_MIN_LENGTH:
                result.append(chunk)
        return result

    result = []
    buf = ""
    for sent in sentences:
        if len(buf) + len(sent) <= chunk_size:
            buf = buf + sent if buf else sent
        else:
            if buf:
                result.append(buf)
            # 重叠：新 chunk 从上一 chunk 末尾截取 overlap 字符开始
            if overlap > 0 and buf:
                buf = buf[-overlap:] + sent if len(buf) >= overlap else sent
            else:
                buf = sent
    if buf:
        result.append(buf)
    return result


# ============================================================
# Embedding 向量化
# ============================================================

def embedding(chunks: list[str]) -> list[list[float]]:
    """对分块列表批量生成 embedding 向量。

    直接委托给 embedding_service.batch_embedding。

    Args:
        chunks: 文本分块列表

    Returns:
        与 chunks 等长的 embedding 向量列表
    """
    if not chunks:
        return []
    logger.info("[knowledge] generating embeddings for %d chunks", len(chunks))
    return batch_embedding(chunks)


# ============================================================
# 文档管理
# ============================================================

def upload_document(
    user_id: int,
    file_name: str,
    raw_bytes: bytes,
    file_type: str = "txt",
    file_path: Optional[str] = None,
    metadata: Optional[dict] = None,
) -> KnowledgeDocument:
    """上传文档：解析 → 分块 → 向量化 → 存储。

    流程：
        1. 根据 file_type 解析原始字节为纯文本
        2. split_document() 智能分块
        3. embedding() 批量生成向量
        4. 创建底层 Document + DocumentChunk（供 vector_service 检索）
        5. 创建 KnowledgeDocument 管理层记录

    Args:
        user_id: 用户 ID
        file_name: 文档名称
        raw_bytes: 文件原始字节
        file_type: 文件类型 (txt / md / pdf)
        file_path: 文件原始路径（可选）
        metadata: 文档元数据（可选），如 {category, source, importance}

    Returns:
        创建好的 KnowledgeDocument ORM 对象
    """
    # 1. 解析文本
    logger.info("[knowledge] parsing document: %s (type=%s, size=%d)",
                file_name, file_type, len(raw_bytes))
    text = parse_document(raw_bytes, file_type)
    logger.info("[knowledge] parsed %d chars from %s", len(text), file_name)

    # 2. 分块
    chunks = split_document(text)
    logger.info("[knowledge] split into %d chunks for %s", len(chunks), file_name)

    # 3. 向量化
    embeddings_list = embedding(chunks)

    db = SessionLocal()
    try:
        # 4. 创建底层 Document 记录（供 vector_service / rag_service 使用）
        doc = Document(
            user_id_fk=user_id,
            filename=file_name,
            file_type=file_type,
            status="active",
        )
        db.add(doc)
        db.flush()  # 获取 doc.id

        # 5. 保存 chunks + embeddings（含 metadata）
        chunk_meta = metadata or {}
        chunk_meta.setdefault("imported_at", datetime.now().isoformat())
        for chunk_text, emb in zip(chunks, embeddings_list):
            db.add(DocumentChunk(
                document_id_fk=doc.id,
                content=chunk_text,
                embedding=emb,
            ))

        # 6. 创建 KnowledgeDocument 管理层记录
        kd = KnowledgeDocument(
            name=file_name,
            file_path=file_path or file_name,
            file_type=file_type,
            status="active",
            chunk_count=len(chunks),
            document_id=doc.id,
            user_id=user_id,
        )
        db.add(kd)
        db.flush()  # 获取 kd.id

        db.commit()
        db.refresh(kd)
        db.refresh(doc)

        logger.info("[knowledge] uploaded id=%d name=%s chunks=%d",
                    kd.id, file_name, len(chunks))
        return kd
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def delete_document(doc_id: int, user_id: int) -> bool:
    """删除知识库文档（级联删除底层 Document + chunks）。

    Args:
        doc_id: KnowledgeDocument ID
        user_id: 操作用户 ID（权限验证）

    Returns:
        True=删除成功, False=文档不存在或无权删除
    """
    db = SessionLocal()
    try:
        kd = (
            db.query(KnowledgeDocument)
            .filter(KnowledgeDocument.id == doc_id)
            .first()
        )
        if kd is None:
            logger.warning("[knowledge] delete failed: doc_id=%d not found", doc_id)
            return False
        if kd.user_id != user_id:
            logger.warning("[knowledge] delete failed: doc_id=%d not owned by user_id=%d",
                          doc_id, user_id)
            return False

        # 标记为已删除
        kd.status = "deleted"

        # 级联删除底层 Document + chunks
        if kd.document_id:
            underlying = db.query(Document).filter(Document.id == kd.document_id).first()
            if underlying:
                db.delete(underlying)  # cascade → DocumentChunks

        db.commit()
        logger.info("[knowledge] deleted doc_id=%d name=%s", doc_id, kd.name)
        return True
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_documents(user_id: int, include_deleted: bool = False) -> list[KnowledgeDocument]:
    """查询用户的所有知识库文档。

    Args:
        user_id: 用户 ID
        include_deleted: 是否包含已删除的文档，默认 False

    Returns:
        KnowledgeDocument 列表（按创建时间倒序）
    """
    db = SessionLocal()
    try:
        q = (
            db.query(KnowledgeDocument)
            .filter(KnowledgeDocument.user_id == user_id)
        )
        if not include_deleted:
            q = q.filter(KnowledgeDocument.status != "deleted")
        q = q.order_by(KnowledgeDocument.created_at.desc())
        return q.all()
    finally:
        db.close()


def get_document_by_id(doc_id: int, user_id: int) -> Optional[KnowledgeDocument]:
    """按 ID 查询单个知识库文档（含权限验证）。

    Args:
        doc_id: KnowledgeDocument ID
        user_id: 操作用户 ID

    Returns:
        KnowledgeDocument | None
    """
    db = SessionLocal()
    try:
        return (
            db.query(KnowledgeDocument)
            .filter(KnowledgeDocument.id == doc_id)
            .filter(KnowledgeDocument.user_id == user_id)
            .first()
        )
    finally:
        db.close()


# ============================================================
# Phase 10-27: 异步文档处理管线
# ============================================================


def create_document_pending(
    user_id: int,
    file_name: str,
    raw_bytes: bytes,
    file_type: str = "txt",
    file_path: Optional[str] = None,
) -> dict:
    """创建待处理文档记录 + AsyncTask，返回给 API 层用于分发 Celery 任务。

    流程:
        1. 创建 KnowledgeDocument（processing_status="pending"，file_content=原始字节）
        2. 创建 AsyncTask（task_type="knowledge_process"，status="pending"）
        3. 关联两者

    Args:
        user_id:   用户 ID
        file_name: 文档名称
        raw_bytes: 文件原始字节
        file_type: 文件类型 (txt / md / pdf)
        file_path: 文件原始路径（可选）

    Returns:
        {"kd_id": int, "task_id": int, "name": str, "file_type": str, "processing_status": "pending"}

    Raises:
        ValueError: 文件过大或类型不支持
    """
    file_size = len(raw_bytes)
    if file_size > MAX_FILE_SIZE:
        raise ValueError(
            f"文件过大: {file_size / 1024 / 1024:.1f}MB，"
            f"最大支持 {MAX_FILE_SIZE / 1024 / 1024:.0f}MB"
        )
    if file_size == 0:
        raise ValueError("文件不能为空")

    db = SessionLocal()
    try:
        # 1. 创建 KnowledgeDocument
        kd = KnowledgeDocument(
            name=file_name,
            file_path=file_path or file_name,
            file_type=file_type,
            status="active",
            processing_status="pending",
            file_content=raw_bytes,
            file_size=file_size,
            chunk_count=0,
            user_id=user_id,
        )
        db.add(kd)
        db.flush()

        # 2. 创建 AsyncTask
        task = AsyncTask(
            user_id=user_id,
            task_type="knowledge_process",
            status="pending",
            progress=0,
            input_data={
                "knowledge_doc_id": kd.id,
                "filename": file_name,
                "file_type": file_type,
                "file_size": file_size,
            },
        )
        db.add(task)
        db.flush()

        # 3. 关联
        kd.task_id = task.id

        db.commit()
        db.refresh(kd)

        logger.info(
            "[knowledge] pending document created: kd_id=%d task_id=%d name=%s size=%d",
            kd.id, task.id, file_name, file_size,
        )
        return {
            "kd_id": kd.id,
            "task_id": task.id,
            "name": kd.name,
            "file_type": kd.file_type,
            "processing_status": "pending",
        }
    except ValueError:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def process_document_async(kd_id: int, task_id: int) -> dict:
    """异步处理文档管线（由 Celery Worker 调用）。

    管线: 读取文件 → 解析文本 → 智能分块 → 向量化 → 保存 Document + Chunks

    Args:
        kd_id:   KnowledgeDocument 主键
        task_id: AsyncTask 主键（用于更新进度）

    Returns:
        {"status": "completed", "kd_id": int, "chunk_count": int, "document_id": int}

    Raises:
        Exception: 任何步骤失败均抛出，由 Celery task 捕获并更新状态为 failed
    """
    db = SessionLocal()
    try:
        # 加载记录
        kd = db.query(KnowledgeDocument).filter(KnowledgeDocument.id == kd_id).first()
        if kd is None:
            raise ValueError(f"KnowledgeDocument not found: id={kd_id}")
        if kd.file_content is None:
            raise ValueError(f"KnowledgeDocument has no file_content: id={kd_id}")

        raw_bytes = bytes(kd.file_content)
        file_type = kd.file_type
        file_name = kd.name
        user_id = kd.user_id

        # --- Step 1: 更新状态为 processing ---
        kd.processing_status = "processing"
        kd.updated_at = datetime.now()
        db.commit()
        _update_async_task(db, task_id, "running", progress=10)
        logger.info("[knowledge] processing started: kd_id=%d name=%s", kd_id, file_name)

        # --- Step 2: 解析文本 ---
        text = parse_document(raw_bytes, file_type)
        logger.info("[knowledge] parsed %d chars from %s", len(text), file_name)
        _update_async_task(db, task_id, "running", progress=30)

        # --- Step 3: 智能分块 ---
        chunks = split_document(text)
        logger.info("[knowledge] split into %d chunks for %s", len(chunks), file_name)
        _update_async_task(db, task_id, "running", progress=50)

        if not chunks:
            raise ValueError(f"文档解析后无有效内容: {file_name}")

        # --- Step 4: 向量化 ---
        embeddings_list = embedding(chunks)
        logger.info("[knowledge] generated %d embeddings for %s", len(embeddings_list), file_name)
        _update_async_task(db, task_id, "running", progress=70)

        # --- Step 5: 创建底层 Document + DocumentChunk 记录 ---
        doc = Document(
            user_id_fk=user_id,
            filename=file_name,
            file_type=file_type,
            status="active",
        )
        db.add(doc)
        db.flush()

        for chunk_text, emb in zip(chunks, embeddings_list):
            db.add(DocumentChunk(
                document_id_fk=doc.id,
                content=chunk_text,
                embedding=emb,
            ))
        db.flush()

        # --- Step 6: 更新 KnowledgeDocument 并清空 file_content ---
        kd.document_id = doc.id
        kd.chunk_count = len(chunks)
        kd.processing_status = "completed"
        kd.error_message = None
        kd.file_content = None  # 释放存储空间
        kd.updated_at = datetime.now()

        _update_async_task(db, task_id, "success", progress=100,
                           output_data={"chunk_count": len(chunks), "document_id": doc.id})

        db.commit()
        logger.info(
            "[knowledge] processing completed: kd_id=%d name=%s chunks=%d doc_id=%d",
            kd_id, file_name, len(chunks), doc.id,
        )
        return {
            "status": "completed",
            "kd_id": kd_id,
            "chunk_count": len(chunks),
            "document_id": doc.id,
        }

    except Exception as e:
        db.rollback()
        err_msg = f"{type(e).__name__}: {e}"
        logger.error("[knowledge] processing failed: kd_id=%d %s\n%s", kd_id, err_msg, traceback.format_exc())

        # 标记失败（新 session 避免 rollback 冲突）
        _mark_document_failed(kd_id, task_id, err_msg)
        raise
    finally:
        db.close()


def _update_async_task(db, task_id: int, status: str, progress: int = 0,
                       output_data: dict | None = None):
    """在当前 db session 内更新 AsyncTask 状态。"""
    task = db.query(AsyncTask).filter(AsyncTask.id == task_id).first()
    if task is None:
        return
    task.status = status
    task.progress = progress
    task.updated_at = datetime.now()
    if output_data is not None:
        task.output_data = output_data
    if status == "success":
        task.completed_at = datetime.now()
        task.progress = 100


def _mark_document_failed(kd_id: int, task_id: int, error_message: str):
    """标记文档处理失败（独立 session，用于异常处理路径）。"""
    db2 = SessionLocal()
    try:
        kd = db2.query(KnowledgeDocument).filter(KnowledgeDocument.id == kd_id).first()
        if kd:
            kd.processing_status = "failed"
            kd.error_message = error_message
            kd.updated_at = datetime.now()

        task = db2.query(AsyncTask).filter(AsyncTask.id == task_id).first()
        if task:
            task.status = "failed"
            task.error = error_message
            task.updated_at = datetime.now()
            task.completed_at = datetime.now()

        db2.commit()
        logger.info("[knowledge] marked failed: kd_id=%d task_id=%d", kd_id, task_id)
    except Exception as e:
        db2.rollback()
        logger.error("[knowledge] _mark_document_failed error: %s", e)
    finally:
        db2.close()


# ============================================================
# Phase 10-27: 知识库统计
# ============================================================


def get_knowledge_stats(user_id: int | None = None) -> dict:
    """获取知识库统计数据。

    Args:
        user_id: 可选，限定用户；None=全库统计

    Returns:
        {
            "total_documents":    int,   # 文档总数（status=active）
            "completed_documents": int,  # 已完成处理的文档数
            "pending_documents":   int,  # 待处理文档数
            "processing_documents": int, # 处理中文档数
            "failed_documents":    int,  # 处理失败文档数
            "total_chunks":        int,  # chunk 总数（仅 completed 文档）
            "total_embeddings":    int,  # embedding 向量总数
        }
    """
    db = SessionLocal()
    try:
        # 文档统计
        q = db.query(KnowledgeDocument).filter(KnowledgeDocument.status == "active")
        if user_id is not None:
            q = q.filter(KnowledgeDocument.user_id == user_id)

        total_docs = q.count()
        completed = q.filter(KnowledgeDocument.processing_status == "completed").count()
        pending = q.filter(KnowledgeDocument.processing_status == "pending").count()
        processing = q.filter(KnowledgeDocument.processing_status == "processing").count()
        failed = q.filter(KnowledgeDocument.processing_status == "failed").count()

        # chunk 统计（仅已完成处理的文档）
        from sqlalchemy import func
        total_chunks = (
            db.query(func.sum(KnowledgeDocument.chunk_count))
            .filter(KnowledgeDocument.status == "active")
            .filter(KnowledgeDocument.processing_status == "completed")
        )
        if user_id is not None:
            total_chunks = total_chunks.filter(KnowledgeDocument.user_id == user_id)
        total_chunks = total_chunks.scalar() or 0

        # embedding 总数 = document_chunks 总数
        chunk_q = db.query(func.count(DocumentChunk.id))
        if user_id is not None:
            chunk_q = (
                chunk_q
                .join(Document, DocumentChunk.document_id_fk == Document.id)
                .filter(Document.user_id_fk == user_id)
            )
        total_embeddings = chunk_q.scalar() or 0

        logger.info(
            "[knowledge] stats: docs=%d (completed=%d pending=%d processing=%d failed=%d) "
            "chunks=%d embeddings=%d",
            total_docs, completed, pending, processing, failed, total_chunks, total_embeddings,
        )

        return {
            "total_documents": total_docs,
            "completed_documents": completed,
            "pending_documents": pending,
            "processing_documents": processing,
            "failed_documents": failed,
            "total_chunks": total_chunks,
            "total_embeddings": total_embeddings,
        }
    finally:
        db.close()


# ============================================================
# Phase 10-35: 批量导入知识库 Markdown 文件
# ============================================================

def _parse_markdown_frontmatter(text: str) -> tuple[dict, str]:
    """解析 Markdown 文件的 YAML frontmatter 元数据。"""
    metadata = {}
    content = text
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) >= 3:
            frontmatter = parts[1].strip()
            content = parts[2].strip()
            for line in frontmatter.split("\n"):
                line = line.strip()
                if ":" in line:
                    key, _, value = line.partition(":")
                    key = key.strip()
                    value = value.strip()
                    metadata[key] = value
    return metadata, content


def batch_import_markdown(
    user_id: int,
    file_paths: list[str],
    base_dir: str,
) -> dict:
    """批量导入 Markdown 知识库文件。

    自动解析 frontmatter 中的 category/title 作为 metadata，
    走完整的 解析 → 分块 → 向量化 → 存储 管线。

    Args:
        user_id: 用户 ID
        file_paths: 相对于 base_dir 的文件路径列表
        base_dir: 知识库根目录

    Returns:
        {"imported": int, "failed": int, "total_chunks": int, "errors": [...]}
    """
    import os

    imported = 0
    failed = 0
    total_chunks = 0
    errors = []

    for rel_path in file_paths:
        full_path = os.path.join(base_dir, rel_path)
        try:
            if not os.path.exists(full_path):
                errors.append(f"文件不存在: {rel_path}")
                failed += 1
                continue

            with open(full_path, "r", encoding="utf-8") as f:
                raw_text = f.read()

            if not raw_text.strip():
                errors.append(f"文件为空: {rel_path}")
                failed += 1
                continue

            # 解析 frontmatter
            frontmatter_meta, content = _parse_markdown_frontmatter(raw_text)

            # 构建 metadata
            metadata = {
                "category": frontmatter_meta.get("category", "未分类"),
                "source": os.path.basename(rel_path),
                "title": frontmatter_meta.get("title", ""),
                "importance": "high",
                "imported_at": datetime.now().isoformat(),
            }

            # 走完整上传管线
            kd = upload_document(
                user_id=user_id,
                file_name=os.path.basename(rel_path),
                raw_bytes=content.encode("utf-8"),
                file_type="md",
                file_path=rel_path,
                metadata=metadata,
            )
            total_chunks += kd.chunk_count
            imported += 1
            logger.info(
                "[knowledge] batch_import: %s → kd_id=%d chunks=%d category=%s",
                rel_path, kd.id, kd.chunk_count, metadata.get("category"),
            )

        except Exception as e:
            errors.append(f"{rel_path}: {e}")
            failed += 1
            logger.error("[knowledge] batch_import failed: %s error=%s", rel_path, e)

    logger.info(
        "[knowledge] batch_import done: imported=%d failed=%d total_chunks=%d",
        imported, failed, total_chunks,
    )

    return {
        "imported": imported,
        "failed": failed,
        "total_chunks": total_chunks,
        "errors": errors,
    }
