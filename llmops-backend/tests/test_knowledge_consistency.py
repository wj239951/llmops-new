# -*- coding: utf-8 -*-
"""知识库双写与文本编码：Chroma 失败必须回滚，非 UTF-8 文本必须是可理解的 4xx。"""
import asyncio
from io import BytesIO

import pytest
from fastapi import HTTPException
from starlette.datastructures import UploadFile

from app.models.knowledge import KnowledgeDocument
from app.services import rag_service
from app.services.file_parser import parse_file
from app.services.rag_service import RAGService


def _boom_sync(self, doc):
    raise RuntimeError("chroma down")


def test_add_document_rolls_back_when_chroma_fails(db_session, monkeypatch):
    monkeypatch.setattr(RAGService, "_sync_to_chroma", _boom_sync)
    with pytest.raises(HTTPException) as exc:
        RAGService().add_document(db_session, "标题", "正文", "a.txt")
    assert exc.value.status_code == 503
    assert "向量库写入失败" in exc.value.detail
    assert "未保存" in exc.value.detail
    assert db_session.query(KnowledgeDocument).count() == 0


def test_create_api_returns_503_when_chroma_fails(client, auth_headers, monkeypatch):
    monkeypatch.setattr(RAGService, "_sync_to_chroma", _boom_sync)
    r = client.post(
        "/api/knowledge",
        json={"title": "标题", "content": "正文"},
        headers=auth_headers,
    )
    assert r.status_code == 503
    assert "向量" in r.json()["detail"]
    listed = client.get("/api/knowledge", headers=auth_headers)
    assert listed.status_code == 200
    assert listed.json() == []


def test_update_document_rolls_back_when_chroma_fails(db_session, monkeypatch):
    doc = KnowledgeDocument(title="旧标题", content="旧正文", source="a.txt")
    db_session.add(doc)
    db_session.commit()
    doc_id = doc.id
    monkeypatch.setattr(RAGService, "_sync_to_chroma", _boom_sync)

    with pytest.raises(HTTPException) as exc:
        RAGService().update_document(db_session, doc_id, title="新标题")
    assert exc.value.status_code == 503
    assert "已回滚" in exc.value.detail
    db_session.expire_all()
    row = db_session.query(KnowledgeDocument).filter_by(id=doc_id).one()
    assert row.title == "旧标题"
    assert row.content == "旧正文"


def test_delete_keeps_mysql_when_vector_delete_fails(db_session, monkeypatch):
    doc = KnowledgeDocument(title="保留", content="正文", source="a.txt")
    db_session.add(doc)
    db_session.commit()
    doc_id = doc.id

    def boom(*args, **kwargs):
        raise RuntimeError("chroma delete failed")

    monkeypatch.setattr(rag_service.vectorstore._collection, "delete", boom)
    with pytest.raises(HTTPException) as exc:
        RAGService().delete_document(db_session, doc_id)
    assert exc.value.status_code == 503
    assert "文档未删除" in exc.value.detail
    db_session.expire_all()
    assert db_session.query(KnowledgeDocument).filter_by(id=doc_id).one().title == "保留"


def test_parse_file_rejects_non_utf8_with_clear_error():
    upload = UploadFile(filename="note.txt", file=BytesIO("中文".encode("gbk")))
    with pytest.raises(ValueError, match="UTF-8"):
        asyncio.run(parse_file(upload))


def test_upload_non_utf8_returns_400(client, auth_headers):
    r = client.post(
        "/api/knowledge/upload",
        files={"file": ("note.txt", "中文".encode("gbk"), "text/plain")},
        headers=auth_headers,
    )
    assert r.status_code == 400
    assert "UTF-8" in r.json()["detail"]
    listed = client.get("/api/knowledge", headers=auth_headers)
    assert listed.json() == []


def test_parse_file_accepts_utf8_bom():
    upload = UploadFile(filename="note.txt", file=BytesIO("\ufeff你好".encode("utf-8")))
    assert asyncio.run(parse_file(upload)) == "你好"
