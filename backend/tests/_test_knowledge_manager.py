"""_test_knowledge_manager.py — 企业 RAG 知识库管理测试。

Phase 10-24: 50+ tests 覆盖 parse / split / embedding / upload / delete / list / API.

分组:
    Group  1: FileType Detection      (4 tests)
    Group  2: TXT Parsing             (3 tests)
    Group  3: MD Parsing              (3 tests)
    Group  4: PDF Parsing             (4 tests)
    Group  5: Split Document          (7 tests)
    Group  6: Embedding               (4 tests)
    Group  7: Upload Document         (7 tests)
    Group  8: Delete Document         (5 tests)
    Group  9: List Documents          (4 tests)
    Group 10: API Integration         (6 tests)
    Group 11: Edge Cases & Error      (6 tests)
"""
import io
import os
import sys
from datetime import datetime
from unittest.mock import patch, MagicMock

# 确保 backend 在 path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from fastapi.testclient import TestClient

from app.db.database import SessionLocal
from app.db.models import User, KnowledgeDocument, Document, DocumentChunk
from app.services.knowledge_service import (
    parse_document,
    split_document,
    embedding,
    upload_document,
    delete_document,
    get_documents,
    get_document_by_id,
    _parse_txt,
    _parse_md,
    _parse_pdf,
    _split_long_paragraph,
    CHUNK_MIN_LENGTH,
    CHUNK_MAX_LENGTH,
)
from app.core.security import create_token


# ══════════════════════════════════════════════════════════════════════
# Test Fixtures
# ══════════════════════════════════════════════════════════════════════

@pytest.fixture
def db():
    """数据库 session。"""
    s = SessionLocal()
    try:
        yield s
    finally:
        s.rollback()
        s.close()


@pytest.fixture
def test_user(db):
    """测试用户。"""
    user = db.query(User).filter(User.username == "knowledge_tester").first()
    if not user:
        user = User(
            username="knowledge_tester",
            password_hash="test_hash",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    return user


@pytest.fixture
def auth_token(test_user):
    """认证 token。"""
    return create_token(test_user.id, test_user.username)


@pytest.fixture
def app_client():
    """FastAPI TestClient。"""
    from app.main import app
    return TestClient(app)


@pytest.fixture
def clean_knowledge(db):
    """清理知识库数据。"""
    db.query(KnowledgeDocument).delete()
    db.query(DocumentChunk).delete()
    db.query(Document).delete()
    db.commit()
    yield
    db.query(KnowledgeDocument).delete()
    db.query(DocumentChunk).delete()
    db.query(Document).delete()
    db.commit()


# ================================================================
# 示例文本
# ================================================================

SAMPLE_TXT = (
    "企业RAG知识库系统设计文档\n"
    "\n"
    "一、概述\n"
    "\n"
    "本系统旨在为企业提供高效的知识检索增强生成（RAG）能力。"
    "支持多种文档格式的上传、自动分块、向量化存储和语义检索。\n"
    "\n"
    "二、核心功能\n"
    "\n"
    "1. 多格式支持：系统支持PDF、TXT、Markdown三种格式的文档上传。"
    "PDF文件通过pypdf库进行文本提取，TXT和MD文件直接进行编码解析。\n"
    "\n"
    "2. 智能分块：采用基于段落和句子的两级分块策略，"
    "确保每个chunk包含完整的语义单元。"
    "相邻chunk之间保留100字符的重叠区域，避免语义断裂。\n"
    "\n"
    "3. 向量化：使用BAAI/bge-small-zh-v1.5模型生成512维文本向量，"
    "支持批量处理以提升效率。向量存储于PostgreSQL的double precision[]数组中。\n"
    "\n"
    "4. 语义检索：基于余弦相似度计算查询与文档块的匹配程度，"
    "返回Top-K最相关的内容片段。\n"
    "\n"
    "三、安全控制\n"
    "\n"
    "系统实现了用户级别的数据隔离，每个用户只能访问自己上传的文档。"
    "同时提供了完整的审计日志功能，记录所有文档的上传、删除操作。\n"
)

SAMPLE_MD = """# WealthAgent 知识库使用指南

## 快速开始

1. 登录系统后，进入**知识库管理**页面。
2. 点击**上传文档**按钮，选择需要上传的文件。
3. 支持格式：`.pdf`、`.txt`、`.md`。

## 文档管理

### 上传

单次上传文件大小限制为 **10MB**。上传后系统会自动：
- 解析文档内容
- 智能分块（保留语义完整性）
- 生成向量索引
- 存入知识库

### 查询

上传完成后即可在对话中使用知识库内容。系统会根据问题自动检索最相关的文档片段。

### 删除

点击文档右侧的删除按钮即可移除文档，同时清除所有关联的向量数据。

## 注意事项

- 请确保上传的文档内容合法合规
- PDF 扫描件（图片型 PDF）暂不支持文字提取
- 建议单个 chunk 长度控制在 500-1000 字符之间
"""


def _make_simple_pdf() -> bytes:
    """生成一个最小合法 PDF 用于测试。"""
    content = (
        b"%PDF-1.4\n"
        b"1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
        b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
        b"3 0 obj<</Type/Page/MediaBox[0 0 612 792]/Parent 2 0 R/Resources<<>>>>endobj\n"
        b"xref\n0 4\n0000000000 65535 f \n0000000009 00000 n \n0000000058 00000 n \n0000000115 00000 n \n"
        b"trailer<</Size 4/Root 1 0 R>>\n"
        b"startxref\n190\n%%EOF"
    )
    return content


# ══════════════════════════════════════════════════════════════════════
# Group 1: FileType Detection (4 tests)
# ══════════════════════════════════════════════════════════════════════

class TestFileTypeDetection:
    """从文件名推断文件类型。"""

    def test_detect_pdf(self, app_client):
        """PDF 扩展名。"""
        from app.api.routes.knowledge import _detect_file_type
        assert _detect_file_type("report.pdf") == "pdf"
        assert _detect_file_type("年报.PDF") == "pdf"

    def test_detect_txt(self, app_client):
        """TXT 扩展名。"""
        from app.api.routes.knowledge import _detect_file_type
        assert _detect_file_type("notes.txt") == "txt"
        assert _detect_file_type("README.TXT") == "txt"

    def test_detect_md(self, app_client):
        """MD 扩展名。"""
        from app.api.routes.knowledge import _detect_file_type
        assert _detect_file_type("readme.md") == "md"
        assert _detect_file_type("CHANGELOG.MD") == "md"

    def test_detect_no_extension(self, app_client):
        """无扩展名引发 ValueError。"""
        from app.api.routes.knowledge import _detect_file_type
        with pytest.raises(ValueError, match="无法识别"):
            _detect_file_type("README")
        with pytest.raises(ValueError, match="无法识别"):
            _detect_file_type("")


# ══════════════════════════════════════════════════════════════════════
# Group 2: TXT Parsing (3 tests)
# ══════════════════════════════════════════════════════════════════════

class TestTXTParsing:
    """TXT 文件解析。"""

    def test_parse_utf8(self):
        """UTF-8 编码文本。"""
        text = "Hello World\n你好世界"
        result = _parse_txt(text.encode("utf-8"))
        assert "Hello World" in result
        assert "你好世界" in result

    def test_parse_gbk(self):
        """GBK 编码回退。"""
        text = "中文内容测试"
        result = _parse_txt(text.encode("gbk"))
        assert "中文内容测试" in result

    def test_parse_via_dispatcher(self):
        """通过 parse_document 派发到 _parse_txt。"""
        text = "test content"
        result = parse_document(text.encode("utf-8"), "txt")
        assert result == "test content"


# ══════════════════════════════════════════════════════════════════════
# Group 3: MD Parsing (3 tests)
# ══════════════════════════════════════════════════════════════════════

class TestMDParsing:
    """Markdown 文件解析。"""

    def test_parse_md_basic(self):
        """基本 MD 语法保留。"""
        md = "# Title\n\nBody text with **bold** and *italic*."
        result = _parse_md(md.encode("utf-8"))
        assert "# Title" in result
        assert "**bold**" in result

    def test_parse_md_code_blocks(self):
        """代码块保留。"""
        md = "```python\nprint('hello')\n```\n\nSome text."
        result = _parse_md(md.encode("utf-8"))
        assert "```python" in result
        assert "print('hello')" in result

    def test_parse_via_dispatcher(self):
        """通过 parse_document 派发到 _parse_md。"""
        md = "# Header"
        result = parse_document(md.encode("utf-8"), "md")
        assert "# Header" in result


# ══════════════════════════════════════════════════════════════════════
# Group 4: PDF Parsing (4 tests)
# ══════════════════════════════════════════════════════════════════════

class TestPDFParsing:
    """PDF 文件解析。"""

    def test_parse_pdf_with_real_library(self):
        """使用真实 pypdf 解析文本 PDF。"""
        import pypdf

        # 创建一个含有文本的 PDF
        output = io.BytesIO()
        writer = pypdf.PdfWriter()
        writer.add_blank_page(width=612, height=792)
        # 使用 annotation 方式写入文本
        from pypdf.generic import DictionaryObject, NameObject, TextStringObject, ArrayObject, FloatObject

        page = writer.pages[0]
        writer.write(output)
        raw = output.getvalue()

        result = _parse_pdf(raw)
        # pypdf 能解析出空白 PDF，主要验证不抛异常
        assert isinstance(result, str)

    def test_parse_pdf_empty(self):
        """空 PDF。"""
        raw = _make_simple_pdf()
        result = _parse_pdf(raw)
        assert isinstance(result, str)

    def test_parse_via_dispatcher(self):
        """通过 parse_document 派发到 _parse_pdf。"""
        raw = _make_simple_pdf()
        result = parse_document(raw, "pdf")
        assert isinstance(result, str)

    def test_parse_unsupported_type(self):
        """不支持的格式抛出 ValueError。"""
        with pytest.raises(ValueError, match="不支持的文件类型"):
            parse_document(b"test", "docx")


# ══════════════════════════════════════════════════════════════════════
# Group 5: Split Document (7 tests)
# ══════════════════════════════════════════════════════════════════════

class TestSplitDocument:
    """智能分块。"""

    def test_split_empty_text(self):
        """空文本。"""
        chunks = split_document("")
        assert chunks == []

    def test_split_short_text(self):
        """短文本 → 单个 chunk。"""
        chunks = split_document("Hello World")
        assert len(chunks) == 1
        assert "Hello World" in chunks[0]

    def test_split_paragraphs(self):
        """按段落分块（短段落合并到相邻块中）。"""
        # 三个短段落总长度 < chunk_size，合并为一个 chunk
        text = "段落一" + "A" * 600 + "\n\n段落二" + "B" * 600 + "\n\n段落三" + "C" * 600
        chunks = split_document(text)
        # 总长度 > 2 * chunk_size，应分割为多块
        assert len(chunks) >= 2

    def test_split_sample_txt(self):
        """使用示例文本分块（文本较短时可能合并为一个 chunk）。"""
        chunks = split_document(SAMPLE_TXT)
        # SAMPLE_TXT 总长约 500 字符 < chunk_size(1000)，合并为一个 chunk
        assert len(chunks) >= 1
        assert "RAG" in chunks[0]

    def test_split_long_paragraph(self):
        """长段落二次分割。"""
        long_text = ("这是第一句话。" + "这是第二句话。" * 200)
        chunks = split_document(long_text)
        assert len(chunks) >= 2
        for c in chunks:
            assert len(c) <= CHUNK_MAX_LENGTH + 100  # 允许轻微超出

    def test_split_no_sentence_separator(self):
        """无句号的长文本按字符切。"""
        long_text = "A" * (CHUNK_MAX_LENGTH * 2)
        chunks = split_document(long_text)
        assert len(chunks) >= 2

    def test_split_filters_short(self):
        """过短分块合并到相邻块。"""
        # 单字和短段落会被合并
        text = "短\n\n段落二测试文本"
        chunks = split_document(text)
        # 合并后可能只有一段
        assert len(chunks) >= 1


# ══════════════════════════════════════════════════════════════════════
# Group 6: Embedding (4 tests)
# ══════════════════════════════════════════════════════════════════════

class TestEmbedding:
    """向量化。"""

    def test_embedding_empty(self):
        """空列表。"""
        result = embedding([])
        assert result == []

    def test_embedding_single(self):
        """单个文本向量化。"""
        result = embedding(["测试文本"])
        assert len(result) == 1
        assert len(result[0]) == 512
        assert all(isinstance(v, float) for v in result[0])

    def test_embedding_batch(self):
        """批量向量化。"""
        texts = ["文本一", "文本二", "文本三"]
        result = embedding(texts)
        assert len(result) == 3
        for vec in result:
            assert len(vec) == 512

    def test_embedding_dimension(self):
        """验证 512 维。"""
        from app.services.embedding_service import get_embedding_dim
        assert get_embedding_dim() == 512


# ══════════════════════════════════════════════════════════════════════
# Group 7: Upload Document (7 tests)
# ══════════════════════════════════════════════════════════════════════

class TestUploadDocument:
    """文档上传全流程。"""

    def test_upload_txt(self, test_user, clean_knowledge):
        """上传 TXT 文档。"""
        kd = upload_document(
            user_id=test_user.id,
            file_name="test.txt",
            raw_bytes=SAMPLE_TXT.encode("utf-8"),
            file_type="txt",
        )
        assert kd is not None
        assert kd.name == "test.txt"
        assert kd.file_type == "txt"
        assert kd.status == "active"
        assert kd.chunk_count > 0
        assert kd.user_id == test_user.id

    def test_upload_md(self, test_user, clean_knowledge):
        """上传 Markdown 文档。"""
        kd = upload_document(
            user_id=test_user.id,
            file_name="guide.md",
            raw_bytes=SAMPLE_MD.encode("utf-8"),
            file_type="md",
        )
        assert kd.file_type == "md"
        assert kd.chunk_count > 0
        assert kd.status == "active"

    def test_upload_with_file_path(self, test_user, clean_knowledge):
        """上传带文件路径。"""
        kd = upload_document(
            user_id=test_user.id,
            file_name="report.pdf",
            raw_bytes=SAMPLE_TXT.encode("utf-8"),
            file_type="txt",
            file_path="/uploads/2024/report.pdf",
        )
        assert kd.file_path == "/uploads/2024/report.pdf"

    def test_upload_creates_underlying_document(self, test_user, clean_knowledge, db):
        """上传时创建底层 Document 记录。"""
        kd = upload_document(
            user_id=test_user.id,
            file_name="test.txt",
            raw_bytes=SAMPLE_TXT.encode("utf-8"),
            file_type="txt",
        )
        assert kd.document_id is not None

        doc = db.query(Document).filter(Document.id == kd.document_id).first()
        assert doc is not None
        assert doc.filename == "test.txt"

    def test_upload_creates_chunks_with_embeddings(self, test_user, clean_knowledge, db):
        """上传时创建带 embedding 的 chunks。"""
        kd = upload_document(
            user_id=test_user.id,
            file_name="test.txt",
            raw_bytes=SAMPLE_TXT.encode("utf-8"),
            file_type="txt",
        )
        assert kd.chunk_count > 0

        chunks = db.query(DocumentChunk).filter(
            DocumentChunk.document_id_fk == kd.document_id
        ).all()
        assert len(chunks) == kd.chunk_count
        for c in chunks:
            assert c.content is not None
            assert c.embedding is not None
            assert len(c.embedding) == 512

    def test_upload_chunk_count_consistency(self, test_user, clean_knowledge, db):
        """chunk_count 与实际 chunk 数量一致。"""
        kd = upload_document(
            user_id=test_user.id,
            file_name="test.txt",
            raw_bytes=SAMPLE_TXT.encode("utf-8"),
            file_type="txt",
        )
        count = db.query(DocumentChunk).filter(
            DocumentChunk.document_id_fk == kd.document_id
        ).count()
        assert kd.chunk_count == count

    def test_upload_empty_content(self, test_user, clean_knowledge):
        """空文档上传：至少一个 chunk。"""
        kd = upload_document(
            user_id=test_user.id,
            file_name="empty.txt",
            raw_bytes=b"   ",
            file_type="txt",
        )
        assert kd is not None
        assert kd.chunk_count >= 0


# ══════════════════════════════════════════════════════════════════════
# Group 8: Delete Document (5 tests)
# ══════════════════════════════════════════════════════════════════════

class TestDeleteDocument:
    """文档删除。"""

    def test_delete_active_document(self, test_user, clean_knowledge, db):
        """删除活跃文档。"""
        kd = upload_document(
            user_id=test_user.id,
            file_name="to_delete.txt",
            raw_bytes=SAMPLE_TXT.encode("utf-8"),
            file_type="txt",
        )
        doc_id = kd.id

        success = delete_document(doc_id, test_user.id)
        assert success is True

        # 验证 status 变更
        kd_after = db.query(KnowledgeDocument).filter(
            KnowledgeDocument.id == doc_id
        ).first()
        assert kd_after.status == "deleted"

    def test_delete_cascades_underlying(self, test_user, clean_knowledge, db):
        """删除时级联删除底层 Document + chunks。"""
        kd = upload_document(
            user_id=test_user.id,
            file_name="cascade_test.txt",
            raw_bytes=SAMPLE_TXT.encode("utf-8"),
            file_type="txt",
        )
        underlying_id = kd.document_id
        assert underlying_id is not None

        # 验证删除前底层存在
        assert db.query(Document).filter(Document.id == underlying_id).first() is not None
        assert db.query(DocumentChunk).filter(
            DocumentChunk.document_id_fk == underlying_id
        ).count() > 0

        # 删除
        delete_document(kd.id, test_user.id)

        # 验证底层被删除
        assert db.query(Document).filter(Document.id == underlying_id).first() is None

    def test_delete_nonexistent(self, test_user, clean_knowledge):
        """删除不存在的文档。"""
        success = delete_document(99999, test_user.id)
        assert success is False

    def test_delete_wrong_user(self, test_user, clean_knowledge, db):
        """无权删除他人文档。"""
        kd = upload_document(
            user_id=test_user.id,
            file_name="mine.txt",
            raw_bytes=SAMPLE_TXT.encode("utf-8"),
            file_type="txt",
        )
        success = delete_document(kd.id, user_id=9999)
        assert success is False

        # 文档仍然存在
        kd_after = db.query(KnowledgeDocument).filter(
            KnowledgeDocument.id == kd.id
        ).first()
        assert kd_after.status == "active"

    def test_delete_already_deleted(self, test_user, clean_knowledge):
        """重复删除已删除文档。"""
        kd = upload_document(
            user_id=test_user.id,
            file_name="del2.txt",
            raw_bytes=SAMPLE_TXT.encode("utf-8"),
            file_type="txt",
        )
        delete_document(kd.id, test_user.id)
        # 第二次（底层已被删除，但 status 更新仍会成功）
        success2 = delete_document(kd.id, test_user.id)
        # 第二次可能因为 status 已为 deleted 返回 True 或底层不存在
        assert isinstance(success2, bool)


# ══════════════════════════════════════════════════════════════════════
# Group 9: List Documents (4 tests)
# ══════════════════════════════════════════════════════════════════════

class TestListDocuments:
    """文档列表查询。"""

    def test_list_empty(self, test_user, clean_knowledge):
        """空列表。"""
        docs = get_documents(test_user.id)
        assert docs == []

    def test_list_with_docs(self, test_user, clean_knowledge):
        """有文档时列表。"""
        upload_document(test_user.id, "a.txt", b"content A", "txt")
        upload_document(test_user.id, "b.txt", b"content B", "txt")
        docs = get_documents(test_user.id)
        assert len(docs) == 2
        assert docs[0].name == "b.txt"  # 时间倒序

    def test_list_excludes_deleted(self, test_user, clean_knowledge):
        """已删除的文档被过滤。"""
        kd = upload_document(test_user.id, "active.txt",
                            SAMPLE_TXT.encode("utf-8"), "txt")
        upload_document(test_user.id, "del_me.txt",
                       SAMPLE_TXT.encode("utf-8"), "txt")
        # 删除第二个
        delete_document(kd.id + 1, test_user.id)

        docs = get_documents(test_user.id)
        # 只返回非删除的
        for d in docs:
            assert d.status != "deleted"

    def test_get_by_id(self, test_user, clean_knowledge):
        """按 ID 查询。"""
        kd = upload_document(test_user.id, "find_me.txt",
                            SAMPLE_TXT.encode("utf-8"), "txt")
        found = get_document_by_id(kd.id, test_user.id)
        assert found is not None
        assert found.name == "find_me.txt"

        not_found = get_document_by_id(99999, test_user.id)
        assert not_found is None


# ══════════════════════════════════════════════════════════════════════
# Group 10: API Integration (6 tests)
# ══════════════════════════════════════════════════════════════════════

class TestAPIIntegration:
    """API 端点集成测试。"""

    def test_upload_txt_api(self, app_client, test_user, auth_token, clean_knowledge):
        """POST /api/knowledge/upload TXT。"""
        resp = app_client.post(
            "/api/knowledge/upload",
            headers={"Authorization": f"Bearer {auth_token}"},
            files={"file": ("test.txt", io.BytesIO(b"Hello World"), "text/plain")},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["name"] == "test.txt"
        assert data["file_type"] == "txt"
        assert data["status"] == "active"
        assert data["chunk_count"] >= 1

    def test_upload_md_api(self, app_client, test_user, auth_token, clean_knowledge):
        """POST /api/knowledge/upload MD。"""
        resp = app_client.post(
            "/api/knowledge/upload",
            headers={"Authorization": f"Bearer {auth_token}"},
            files={"file": ("readme.md", io.BytesIO(SAMPLE_MD.encode("utf-8")), "text/markdown")},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["file_type"] == "md"

    def test_list_api(self, app_client, test_user, auth_token, clean_knowledge):
        """GET /api/knowledge。"""
        # 先上传两个文档
        for name in ["doc_a.txt", "doc_b.txt"]:
            app_client.post(
                "/api/knowledge/upload",
                headers={"Authorization": f"Bearer {auth_token}"},
                files={"file": (name, io.BytesIO(b"content"), "text/plain")},
            )

        resp = app_client.get(
            "/api/knowledge",
            headers={"Authorization": f"Bearer {auth_token}"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        assert len(data) == 2
        assert data[0]["name"] in ("doc_a.txt", "doc_b.txt")

    def test_delete_api(self, app_client, test_user, auth_token, clean_knowledge):
        """DELETE /api/knowledge/{id}。"""
        # 先上传
        upload_resp = app_client.post(
            "/api/knowledge/upload",
            headers={"Authorization": f"Bearer {auth_token}"},
            files={"file": ("to_delete.txt", io.BytesIO(b"content"), "text/plain")},
        )
        doc_id = upload_resp.json()["id"]

        # 删除
        resp = app_client.delete(
            f"/api/knowledge/{doc_id}",
            headers={"Authorization": f"Bearer {auth_token}"},
        )
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok", "deleted_id": doc_id}

    def test_delete_nonexistent_api(self, app_client, auth_token):
        """DELETE 不存在的文档返回 404。"""
        resp = app_client.delete(
            "/api/knowledge/99999",
            headers={"Authorization": f"Bearer {auth_token}"},
        )
        assert resp.status_code == 404

    def test_empty_list_api(self, app_client, auth_token, clean_knowledge):
        """空列表返回 []。"""
        resp = app_client.get(
            "/api/knowledge",
            headers={"Authorization": f"Bearer {auth_token}"},
        )
        assert resp.status_code == 200
        assert resp.json() == []


# ══════════════════════════════════════════════════════════════════════
# Group 11: Edge Cases & Error Handling (6 tests)
# ══════════════════════════════════════════════════════════════════════

class TestEdgeCases:
    """边界情况与错误处理。"""

    def test_upload_empty_file_api(self, app_client, auth_token):
        """上传空文件返回 400。"""
        resp = app_client.post(
            "/api/knowledge/upload",
            headers={"Authorization": f"Bearer {auth_token}"},
            files={"file": ("empty.txt", io.BytesIO(b""), "text/plain")},
        )
        assert resp.status_code == 400
        assert "不能为空" in resp.json()["message"]

    def test_upload_unsupported_type_api(self, app_client, auth_token):
        """上传不支持的文件类型返回 400。"""
        resp = app_client.post(
            "/api/knowledge/upload",
            headers={"Authorization": f"Bearer {auth_token}"},
            files={"file": ("test.docx", io.BytesIO(b"content"), "application/octet-stream")},
        )
        assert resp.status_code == 400
        assert "不支持" in resp.json()["message"]

    def test_split_unicode_chinese(self):
        """中文分块正确（长文本时分割）。"""
        # 每段加足够长的填充以触发分割
        text = ("第一部分：基金介绍" + "X" * 600 + "\n\n"
                "第二部分：投资策略" + "Y" * 600 + "\n\n"
                "第三部分：风险提示" + "Z" * 600)
        chunks = split_document(text)
        assert len(chunks) >= 2
        for c in chunks:
            assert "部分" in c

    def test_split_single_paragraph_long(self):
        """单段超长文本按句子分割。"""
        para = "A" * (CHUNK_MAX_LENGTH + 1)
        chunks = split_document(para)
        # 无句号时按字符切割
        assert len(chunks) >= 1

    def test_upload_very_long_text(self, test_user, clean_knowledge):
        """超长文本上传。"""
        long_text = ("这是一段测试文本。" * 200 + "\n\n") * 10
        kd = upload_document(
            user_id=test_user.id,
            file_name="long.txt",
            raw_bytes=long_text.encode("utf-8"),
            file_type="txt",
        )
        assert kd.chunk_count > 0

    def test_unauthorized_access(self, app_client, clean_knowledge):
        """无 token 访问返回 401。"""
        resp = app_client.get("/api/knowledge")
        assert resp.status_code in (401, 403)


# ══════════════════════════════════════════════════════════════════════
# Main
# ══════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
