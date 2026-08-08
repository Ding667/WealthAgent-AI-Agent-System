"""文档管理接口：上传文件、查询文档列表。"""
from fastapi import APIRouter, Depends, UploadFile, File

from app.services.document_service import create_document, get_documents
from app.db.models import User
from app.core.security import get_current_user
from app.core.logger import get_logger

logger = get_logger(__name__)
router = APIRouter()


@router.post("/documents/upload")
def upload_document(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    """上传文档：读取 .txt 文件 → 分块 → 存入知识库。

    需要 Authorization header: Bearer <token>

    请求: multipart/form-data
        file: 文本文件（.txt）

    返回:
        id, filename, file_type, chunk_count, status
    """
    user_id = current_user.id

    # 读取文件内容
    raw = file.file.read()
    try:
        content = raw.decode("utf-8")
    except UnicodeDecodeError:
        content = raw.decode("gbk", errors="replace")

    # 判断文件类型
    filename = file.filename or "untitled.txt"
    file_type = filename.rsplit(".", 1)[-1].lower() if "." in filename else "txt"

    logger.info("[document] upload user_id=%d filename=%s size=%d", user_id, filename, len(content))

    doc = create_document(
        user_id=user_id,
        filename=filename,
        content=content,
        file_type=file_type,
    )

    chunk_count = len(doc.chunks) if doc.chunks else 0
    logger.info("[document] saved id=%d chunks=%d", doc.id, chunk_count)

    return {
        "id": doc.id,
        "filename": doc.filename,
        "file_type": doc.file_type,
        "chunk_count": chunk_count,
        "status": doc.status,
        "created_at": doc.created_at.isoformat(),
    }


@router.get("/documents")
def list_documents(current_user: User = Depends(get_current_user)):
    """查询当前用户的所有文档。

    需要 Authorization header: Bearer <token>

    示例: GET /api/documents
    """
    docs = get_documents(user_id=current_user.id)
    return [
        {
            "id": d.id,
            "filename": d.filename,
            "file_type": d.file_type,
            "status": d.status,
            "chunk_count": len(d.chunks) if d.chunks else 0,
            "created_at": d.created_at.isoformat(),
        }
        for d in docs
    ]
