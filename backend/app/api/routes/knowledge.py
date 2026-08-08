"""知识库管理接口：上传、查询、删除文档。

Phase 10-27: 异步处理管线
    POST   /api/knowledge/upload       — 上传文件 → 创建待处理记录 → 分发 Celery
    POST   /api/knowledge/upload-sync  — 同步上传（Phase 10-24 兼容，直接处理完毕）
    GET    /api/knowledge              — 查询当前用户所有文档（含 processing_status）
    GET    /api/knowledge/stats        — 知识库统计（文档数/chunk数/embedding数）
    GET    /api/knowledge/{id}/status  — 查询单个文档处理状态
    DELETE /api/knowledge/{id}         — 删除指定文档

Phase 10-50: 产品化完善
    GET    /api/knowledge/{id}/chunks   — 获取文档分块内容预览

需要 Authorization header: Bearer <token>
"""

from fastapi import APIRouter, Depends, UploadFile, File, HTTPException

from app.services.knowledge_service import (
    upload_document,
    get_documents,
    get_document_by_id,
    delete_document,
    create_document_pending,
    get_knowledge_stats,
)
# async_process_document 延迟导入（避免触发 Celery 依赖链）
from app.db.models import User, DocumentChunk
from app.db.database import SessionLocal
from app.core.security import get_current_user
from app.core.logger import get_logger
from app.security.rate_limiter import rate_limit

logger = get_logger(__name__)
router = APIRouter()

# 支持的文件类型
ALLOWED_TYPES = {"txt", "md", "pdf"}


def _detect_file_type(filename: str) -> str:
    """从文件名推断文件类型。

    Returns:
        文件类型字符串 (txt/md/pdf)

    Raises:
        ValueError: 不支持的文件扩展名
    """
    if not filename or "." not in filename:
        raise ValueError(f"无法识别的文件类型（缺少扩展名）: {filename}")
    ext = filename.rsplit(".", 1)[-1].lower()
    if ext not in ALLOWED_TYPES:
        raise ValueError(f"不支持的文件类型: .{ext}，支持: {', '.join(sorted(ALLOWED_TYPES))}")
    return ext


@router.post("/knowledge/upload")
def knowledge_upload(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    _rl: None = Depends(rate_limit("upload")),
):
    """上传知识库文档（异步处理）。

    支持 PDF / TXT / Markdown 格式。
    文件保存后立即返回 pending 状态，由 Celery Worker 异步执行：
    解析 → 分块 → 向量化 → 存入向量检索引擎。

    请求: multipart/form-data
        file: 文档文件（.pdf / .txt / .md）

    返回:
        {
            "id": 1,
            "name": "基金年报2024.pdf",
            "file_type": "pdf",
            "processing_status": "pending",
            "task_id": 42
        }
    """
    user_id = current_user.id

    raw_bytes = file.file.read()
    filename = file.filename or "untitled.txt"

    if len(raw_bytes) == 0:
        raise HTTPException(status_code=400, detail="文件不能为空")

    try:
        file_type = _detect_file_type(filename)

        logger.info("[knowledge-api] async upload user_id=%d filename=%s type=%s size=%d",
                    user_id, filename, file_type, len(raw_bytes))

        # 1. 创建待处理记录 + AsyncTask
        pending = create_document_pending(
            user_id=user_id,
            file_name=filename,
            raw_bytes=raw_bytes,
            file_type=file_type,
            file_path=filename,
        )

        # 2. 分发 Celery 任务（延迟导入避免触发 Celery 依赖链）
        from app.tasks.async_tasks import async_process_document
        celery_task = async_process_document.delay(
            knowledge_doc_id=pending["kd_id"],
            async_task_id=pending["task_id"],
        )
        logger.info("[knowledge-api] celery task dispatched: kd_id=%d celery_id=%s",
                    pending["kd_id"], celery_task.id)

    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception("[knowledge-api] async upload failed: %s", e)
        raise HTTPException(status_code=500, detail=f"上传失败: {e}")

    return {
        "id": pending["kd_id"],
        "name": pending["name"],
        "file_type": pending["file_type"],
        "processing_status": "pending",
        "task_id": pending["task_id"],
    }


@router.post("/knowledge/upload-sync")
def knowledge_upload_sync(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    """上传知识库文档（同步处理，Phase 10-24 兼容接口）。

    直接在当前请求中完成解析 → 分块 → 向量化 → 存储。
    适用于小文件快速上传，或不需要异步管线的场景。
    """
    user_id = current_user.id
    raw_bytes = file.file.read()
    filename = file.filename or "untitled.txt"

    if len(raw_bytes) == 0:
        raise HTTPException(status_code=400, detail="文件不能为空")

    try:
        file_type = _detect_file_type(filename)
        logger.info("[knowledge-api] sync upload user_id=%d filename=%s type=%s size=%d",
                    user_id, filename, file_type, len(raw_bytes))

        kd = upload_document(
            user_id=user_id,
            file_name=filename,
            raw_bytes=raw_bytes,
            file_type=file_type,
            file_path=filename,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception("[knowledge-api] sync upload failed: %s", e)
        raise HTTPException(status_code=500, detail=f"上传失败: {e}")

    return {
        "id": kd.id,
        "name": kd.name,
        "file_path": kd.file_path,
        "file_type": kd.file_type,
        "status": kd.status,
        "processing_status": kd.processing_status if hasattr(kd, "processing_status") else "completed",
        "chunk_count": kd.chunk_count,
        "created_at": kd.created_at.isoformat(),
    }


@router.get("/knowledge")
def knowledge_list(current_user: User = Depends(get_current_user)):
    """查询当前用户的所有知识库文档。

    示例: GET /api/knowledge

    返回:
        [
            {
                "id": 1,
                "name": "基金年报2024.pdf",
                "file_path": "基金年报2024.pdf",
                "file_type": "pdf",
                "status": "active",
                "chunk_count": 12,
                "created_at": "2024-01-15T10:30:00"
            }
        ]
    """
    docs = get_documents(user_id=current_user.id)
    return [
        {
            "id": d.id,
            "name": d.name,
            "file_path": d.file_path,
            "file_type": d.file_type,
            "status": d.status,
            "processing_status": getattr(d, "processing_status", "completed"),
            "chunk_count": d.chunk_count,
            "file_size": getattr(d, "file_size", 0),
            "error_message": getattr(d, "error_message", None),
            "task_id": getattr(d, "task_id", None),
            "created_at": d.created_at.isoformat(),
        }
        for d in docs
    ]


@router.get("/knowledge/stats")
def knowledge_stats(current_user: User = Depends(get_current_user)):
    """获取知识库统计数据。

    示例: GET /api/knowledge/stats

    返回:
        {
            "total_documents": 15,
            "completed_documents": 12,
            "pending_documents": 1,
            "processing_documents": 1,
            "failed_documents": 1,
            "total_chunks": 340,
            "total_embeddings": 340
        }
    """
    return get_knowledge_stats(user_id=current_user.id)


@router.get("/knowledge/{doc_id}/status")
def knowledge_doc_status(
    doc_id: int,
    current_user: User = Depends(get_current_user),
):
    """查询单个文档的处理状态。

    示例: GET /api/knowledge/1/status

    返回:
        {
            "id": 1,
            "name": "基金年报2024.pdf",
            "processing_status": "completed",
            "chunk_count": 12,
            "error_message": null
        }
    """
    doc = get_document_by_id(doc_id=doc_id, user_id=current_user.id)
    if doc is None:
        raise HTTPException(status_code=404, detail=f"文档不存在: id={doc_id}")

    return {
        "id": doc.id,
        "name": doc.name,
        "processing_status": getattr(doc, "processing_status", "completed"),
        "chunk_count": doc.chunk_count,
        "file_size": getattr(doc, "file_size", 0),
        "error_message": getattr(doc, "error_message", None),
        "task_id": getattr(doc, "task_id", None),
        "created_at": doc.created_at.isoformat(),
    }


@router.delete("/knowledge/{doc_id}")
def knowledge_delete(
    doc_id: int,
    current_user: User = Depends(get_current_user),
):
    """删除指定知识库文档（级联删除向量数据）。

    示例: DELETE /api/knowledge/1

    返回:
        {"status": "ok", "deleted_id": 1}
    """
    # 先检查文档是否存在
    doc = get_document_by_id(doc_id=doc_id, user_id=current_user.id)
    if doc is None:
        raise HTTPException(
            status_code=404,
            detail=f"文档不存在或无权删除: id={doc_id}",
        )

    success = delete_document(doc_id=doc_id, user_id=current_user.id)
    if not success:
        raise HTTPException(
            status_code=404,
            detail=f"文档不存在或无权删除: id={doc_id}",
        )

    return {"status": "ok", "deleted_id": doc_id}


@router.get("/knowledge/{doc_id}/chunks")
def knowledge_chunks(
    doc_id: int,
    limit: int = 10,
    current_user: User = Depends(get_current_user),
):
    """获取文档的分块内容预览。

    示例: GET /api/knowledge/1/chunks?limit=10

    返回:
        {
            "doc_name": "基金基础知识.md",
            "chunks": [
                {"index": 0, "content": "...", "char_count": 250},
                ...
            ]
        }
    """
    doc = get_document_by_id(doc_id=doc_id, user_id=current_user.id)
    if doc is None:
        raise HTTPException(status_code=404, detail=f"文档不存在: id={doc_id}")

    db = SessionLocal()
    try:
        chunks = (
            db.query(DocumentChunk)
            .filter(DocumentChunk.document_id_fk == doc.document_id)
            .order_by(DocumentChunk.id)
            .limit(limit)
            .all()
        )
        return {
            "doc_name": doc.name,
            "total_chunks": doc.chunk_count,
            "chunks": [
                {
                    "index": c.id,
                    "content": c.content[:300] if c.content else "",
                    "char_count": len(c.content) if c.content else 0,
                }
                for c in chunks
            ],
        }
    finally:
        db.close()


@router.post("/knowledge/batch-import")
def knowledge_batch_import(
    base_dir: str = "knowledge_base",
    current_user: User = Depends(get_current_user),
    _rl: None = Depends(rate_limit("upload")),
):
    """批量导入知识库 Markdown 文件（Phase 10-35）。

    扫描 base_dir 下的所有 .md 文件，自动解析 frontmatter 元数据，
    走完整 解析 → 分块 → 向量化 → 存储 管线。

    请求: POST /api/knowledge/batch-import?base_dir=knowledge_base

    返回:
        {"imported": 32, "failed": 0, "total_chunks": 180, "errors": []}
    """
    import os
    from app.services.knowledge_service import batch_import_markdown

    user_id = current_user.id
    full_base = os.path.abspath(base_dir)

    if not os.path.isdir(full_base):
        raise HTTPException(status_code=400, detail=f"知识库目录不存在: {full_base}")

    # 递归扫描所有 .md 文件
    md_files = []
    for root, dirs, files in os.walk(full_base):
        for f in files:
            if f.endswith(".md"):
                abs_path = os.path.join(root, f)
                rel_path = os.path.relpath(abs_path, full_base)
                md_files.append(rel_path)

    if not md_files:
        raise HTTPException(status_code=400, detail=f"知识库目录下未找到 .md 文件: {full_base}")

    logger.info("[knowledge-api] batch_import: user_id=%d base=%s files=%d",
                user_id, full_base, len(md_files))

    result = batch_import_markdown(
        user_id=user_id,
        file_paths=md_files,
        base_dir=full_base,
    )

    return result

