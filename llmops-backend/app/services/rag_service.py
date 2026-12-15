# 知识库业务逻辑，包括保存知识、检索知识、拼接上下文（支持公共基座只读共享 + 用户私有文档多租户隔离）。
import logging
import os
import re
import threading
import time
from dataclasses import dataclass, replace

import chromadb
from fastapi import HTTPException
from langchain_community.embeddings import OllamaEmbeddings
from langchain_community.vectorstores import Chroma
from langchain_core.embeddings import Embeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from openai import OpenAI
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.knowledge import KnowledgeDocument
from app.services.hybrid_service import current_search_user_id

stop_words_file = os.path.join(str(os.path.dirname(__file__)), "Disable_word_list.txt")

logger = logging.getLogger(__name__)

# 标记 Chroma 集合里的历史向量是否已全部补齐 owner_id 元数据（0=公共基座，>0=用户私有）
_CHROMA_OWNER_READY = False
_TENANT_FILTERED = object()
_UNSET = object()
_CHROMA_WRITE_LOCK = threading.RLock()

# 型号/编号型 token：zx-2026、ga-90、wns2-1.25-q、kyn28；含数字且长度 >= 4 才算，避免把普通英文词当编号
_ID_TOKEN_RE = re.compile(r"[a-z0-9]+(?:[-_.][a-z0-9]+)*")


def exact_tokens(query: str) -> set[str]:
    """抽取查询中的型号/编号 token（小写），供「精确编号豁免」使用。"""
    return {
        t for t in _ID_TOKEN_RE.findall(query.lower())
        if len(t) >= 4 and any(ch.isdigit() for ch in t)
    }


def has_exact_hit(query: str, content: str) -> bool:
    """片段原文是否逐字包含查询中的某个型号/编号。"""
    if not content:
        return False
    tokens = exact_tokens(query)
    if not tokens:
        return False
    lowered = content.lower()
    return any(tok in lowered for tok in tokens)


class SiliconFlowEmbeddings(Embeddings):
    """硅基流动 bge-m3 向量化。直接用 openai 客户端对接其 OpenAI 兼容端点。"""

    def __init__(self, model: str, base_url: str, api_key: str):
        self._client = OpenAI(base_url=base_url, api_key=api_key)
        self._model = model

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        resp = self._client.embeddings.create(model=self._model, input=list(texts))
        return [d.embedding for d in resp.data]

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]


def _build_embeddings():
    if settings.EMBEDDING_PROVIDER == "siliconflow":
        return SiliconFlowEmbeddings(
            model=settings.SILICONFLOW_EMBEDDING_MODEL,
            base_url=settings.SILICONFLOW_EMBEDDING_BASE_URL,
            api_key=settings.SILICONFLOW_API_KEY,
        )
    return OllamaEmbeddings(
        model=settings.OLLAMA_EMBEDDING_MODEL,
        base_url=settings.OLLAMA_EMBEDDING_BASE_URL,
    )


embeddings = _build_embeddings()

_CHROMA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "chroma_db",
)

_COLLECTION = "knowledge_bge_m3"
_SPACE = {"hnsw:space": "cosine"}


def _open_vectorstore():
    """打开/重建向量库。space 只在建 collection 时生效，旧 space 改不了，必须重建。"""
    client = chromadb.PersistentClient(path=_CHROMA_DIR)
    try:
        col = client.get_collection(_COLLECTION)
    except Exception:
        col = None
    if col is not None and (col.metadata or {}).get("hnsw:space") != "cosine":
        print(f"[rag_service] collection '{_COLLECTION}' 是旧 l2 空间，删除重建为 cosine。")
        client.delete_collection(_COLLECTION)
        col = None
    if col is None:
        client.create_collection(_COLLECTION, metadata=_SPACE)
        print(
            f"[rag_service] 已创建 cosine collection '{_COLLECTION}'；"
            f"向量需从 MySQL 重新灌：python tools/reindex_knowledge.py。"
        )
    return Chroma(
        client=client,
        collection_name=_COLLECTION,
        embedding_function=embeddings,
    )


vectorstore = _open_vectorstore()


def ensure_chroma_owner_metadata(db: Session) -> int:
    """原位补齐 Chroma 历史向量的 owner_id 元数据（0=公共基座，>0=用户私有），无需重新调 embedding API。"""
    global _CHROMA_OWNER_READY
    try:
        data = vectorstore._collection.get(include=["metadatas"])
    except Exception as exc:
        logger.warning("读取 Chroma 元数据失败，跳过 owner_id 补齐：%s", exc)
        return 0
    if not isinstance(data, dict):
        return 0
    ids = data.get("ids")
    metas = data.get("metadatas")
    if not isinstance(ids, list) or not isinstance(metas, list):
        return 0
    if not ids:
        _CHROMA_OWNER_READY = True
        return 0

    missing_indices = [
        idx for idx, m in enumerate(metas)
        if not isinstance(m, dict) or "owner_id" not in m
    ]
    if not missing_indices:
        _CHROMA_OWNER_READY = True
        return 0

    doc_owners = {
        int(doc_id): (int(uid) if uid is not None else 0)
        for doc_id, uid in db.query(KnowledgeDocument.id, KnowledgeDocument.user_id).all()
    }
    upd_ids: list[str] = []
    upd_metas: list[dict] = []
    for idx in missing_indices:
        old_meta = dict(metas[idx] or {})
        raw_doc_id = old_meta.get("id")
        owner_id = doc_owners.get(int(raw_doc_id), 0) if isinstance(raw_doc_id, (int, float)) else 0
        old_meta["owner_id"] = owner_id
        upd_ids.append(ids[idx])
        upd_metas.append(old_meta)

    batch_size = 200
    with _CHROMA_WRITE_LOCK:
        for start in range(0, len(upd_ids), batch_size):
            vectorstore._collection.update(
                ids=upd_ids[start : start + batch_size],
                metadatas=upd_metas[start : start + batch_size],
            )
    _CHROMA_OWNER_READY = True
    _invalidate_hybrid_index()
    logger.info("已原位补齐 %d 条 Chroma 向量的多租户 owner_id 元数据", len(upd_ids))
    return len(upd_ids)


def _invalidate_hybrid_index() -> None:
    """文档增删改后让混合检索索引懒重建（未开启混合检索时是空操作）。"""
    from app.services import hybrid_service

    hybrid_service.invalidate()


text_splitter = RecursiveCharacterTextSplitter(
    chunk_size=500,
    chunk_overlap=50,
    separators=["\n\n", "\n", "。", "！", "？", "；", "，", " ", ""],
)
with open(stop_words_file, encoding="utf-8") as f:
    stop_words = set(f.read().split())


class RetrievalFailed(Exception):
    """向量检索基础设施失败（embedding / Chroma）。"""


@dataclass
class RetrievedChunk:
    title: str
    content: str
    source: str | None
    score: float
    doc_id: int | None = None
    chunk: int | None = None
    match: str = "vector"


def _doc_visible_to_user(doc: KnowledgeDocument, user_id: int | None) -> bool:
    if doc.user_id is None:
        return True
    return user_id is not None and int(doc.user_id) == int(user_id)


class RAGService:
    @staticmethod
    def _visible_clause(user_id: int | None):
        if user_id is None:
            return KnowledgeDocument.user_id.is_(None)
        return or_(KnowledgeDocument.user_id.is_(None), KnowledgeDocument.user_id == user_id)

    def add_document(
        self,
        db: Session,
        title: str,
        content: str,
        source: str | None = None,
        user_id: int | None = None,
    ):
        doc = KnowledgeDocument(title=title, content=content, source=source, user_id=user_id)
        db.add(doc)
        db.flush()
        try:
            self._sync_to_chroma(doc)
            db.commit()
        except Exception as exc:
            doc_id = doc.id
            db.rollback()
            self._drop_vectors(doc_id)
            logger.warning("知识库写入已回滚（向量写入失败）：%s", exc)
            raise HTTPException(
                status_code=503,
                detail="向量库写入失败，文档未保存，MySQL 与向量库已保持一致。",
            ) from exc
        db.refresh(doc)
        return doc

    def list_documents(
        self,
        db: Session,
        offset: int = 0,
        limit: int | None = None,
        user_id: int | None = None,
    ):
        """按私有优先 + id 倒序返回当前用户可见文档（自身私有文档 + 系统公共文档）。"""
        q = db.query(KnowledgeDocument).filter(self._visible_clause(user_id))
        if user_id is not None:
            q = q.order_by(KnowledgeDocument.user_id.is_(None).asc(), KnowledgeDocument.id.desc())
        else:
            q = q.order_by(KnowledgeDocument.id.desc())
        if limit is not None:
            q = q.offset(max(offset, 0)).limit(limit)
        return q.all()

    def count_documents(self, db: Session, user_id: int | None = None) -> int:
        return db.query(KnowledgeDocument).filter(self._visible_clause(user_id)).count()

    def search(
        self,
        db: Session,
        query: str,
        limit: int | None = None,
        use_rerank: bool | None = None,
        timing: dict | None = None,
        user_id: int | None | object = _UNSET,
    ):
        """检索：宽召回（可选混合，按当前用户租户范围过滤）→（可选）精排 → 阈值过滤 → 截断。"""
        if not query.strip():
            return []

        token = current_search_user_id.set(user_id) if user_id is not _UNSET else None
        try:
            feed_topk = limit if limit is not None else settings.RAG_FEED_TOPK
            rerank_requested, rerank_available, _ = self.rerank_state(use_rerank)
            if rerank_requested:
                candidate_k = max(settings.RAG_RERANK_CANDIDATE_K, feed_topk)
            else:
                candidate_k = max(feed_topk, settings.RAG_CANDIDATE_K)

            t_retrieve = time.perf_counter()
            if not rerank_requested:
                from app.services import query_decompose

                subs = query_decompose.decompose(query)
                if len(subs) > 1:
                    return self._multi_query_cosine(db, subs, candidate_k, feed_topk, timing)

            chunks = self._retrieve_candidates(db, query, candidate_k)
            if chunks is None:
                raise RetrievalFailed("向量检索失败")
            if timing is not None:
                timing["retrieve_ms"] = int((time.perf_counter() - t_retrieve) * 1000)

            if rerank_requested:
                t_rerank = time.perf_counter()
                from app.services import rerank_service

                if rerank_available:
                    try:
                        passed = self._rerank_passed(db, query, chunks, candidate_k)
                        if timing is not None:
                            timing["rerank_ms"] = int((time.perf_counter() - t_rerank) * 1000)
                        return self._cut(passed, feed_topk)
                    except Exception as exc:  # pragma: no cover - 运行时保护
                        logger.warning("RAG rerank 调用失败，回退 cosine 检索：%s", exc)
                if timing is not None:
                    timing["rerank_ms"] = int((time.perf_counter() - t_rerank) * 1000)

            bypass = settings.RAG_HYBRID_EXACT_BYPASS
            passed = [
                c for c in chunks
                if c.score >= settings.RAG_SCORE_THRESHOLD or (bypass and c.match == "exact")
            ]
            passed.sort(key=lambda c: (c.match == "exact", c.score), reverse=True)
            return self._cut(passed, feed_topk)
        finally:
            if token is not None:
                current_search_user_id.reset(token)

    def _cut(self, chunks, feed_topk: int):
        if not settings.RAG_DEDUP_BY_DOC:
            return chunks[:feed_topk]
        seen = set()
        out = []
        for c in chunks:
            key = c.doc_id if c.doc_id is not None else ("no-id", c.title, c.chunk)
            if key in seen:
                continue
            seen.add(key)
            out.append(c)
            if len(out) >= feed_topk:
                break
        return out

    def _retrieve_candidates(self, db, query: str, candidate_k: int) -> list[RetrievedChunk]:
        if settings.RAG_HYBRID_ENABLED:
            from app.services import hybrid_service

            if hybrid_service.is_available():
                try:
                    return self._hybrid_candidates(db, query, candidate_k)
                except Exception as exc:  # pragma: no cover - 运行时保护
                    logger.warning("RAG 混合检索失败，回退纯向量检索：%s", exc)
        try:
            return self._dense_chunks(db, query, candidate_k)
        except Exception as exc:
            logger.warning("RAG 向量检索失败：%s", exc)
            raise RetrievalFailed("向量检索失败") from exc

    def _multi_query_cosine(
        self,
        db,
        subs: list[str],
        candidate_k: int,
        feed_topk: int,
        timing: dict | None = None,
    ) -> list[RetrievedChunk]:
        started = time.perf_counter()
        bypass = settings.RAG_HYBRID_EXACT_BYPASS
        best: dict[tuple, RetrievedChunk] = {}
        for sub in subs:
            chunks = self._retrieve_candidates(db, sub, candidate_k)
            if not chunks:
                continue
            for c in chunks:
                if c.score < settings.RAG_SCORE_THRESHOLD and not (bypass and c.match == "exact"):
                    continue
                key = (c.doc_id, c.chunk)
                if key not in best or c.score > best[key].score:
                    best[key] = c
        if timing is not None:
            timing["retrieve_ms"] = int((time.perf_counter() - started) * 1000)
        ordered = sorted(best.values(), key=lambda c: (c.match == "exact", c.score), reverse=True)
        return self._cut(ordered, feed_topk)

    def _rerank_passed(self, db, query: str, chunks, candidate_k: int) -> list[RetrievedChunk]:
        from app.services import query_decompose, rerank_service

        threshold = settings.RAG_RERANK_SCORE_THRESHOLD
        subs = query_decompose.decompose(query)
        if len(subs) == 1:
            reranked = rerank_service.rerank_chunks(query, chunks)
            return [c for c in reranked if c.score >= threshold]
        best: dict[tuple, RetrievedChunk] = {}
        for sub in subs:
            sub_chunks = chunks if sub == query else self._retrieve_candidates(db, sub, candidate_k)
            if sub_chunks is None:
                continue
            for c in rerank_service.rerank_chunks(sub, sub_chunks):
                if c.score < threshold:
                    continue
                key = (c.doc_id, c.chunk)
                if key not in best or c.score > best[key].score:
                    best[key] = c
        return sorted(best.values(), key=lambda c: c.score, reverse=True)

    def rerank_state(self, use_rerank: bool | None = None) -> tuple[bool, bool, str]:
        requested = (
            bool(settings.RAG_RERANK_ENABLED) if use_rerank is None else bool(use_rerank)
        )
        available = False
        if requested:
            from app.services import rerank_service

            available = rerank_service.is_available(force=(use_rerank is True))
        return requested, available, ("rerank" if available else "cosine")

    def active_score_config(self, use_rerank: bool | None = None) -> tuple[float, float, str]:
        _requested, _available, score_mode = self.rerank_state(use_rerank)
        if score_mode == "rerank":
            return (
                settings.RAG_RERANK_SCORE_THRESHOLD,
                settings.RAG_RERANK_WEAK_MARGIN,
                "rerank",
            )
        return settings.RAG_SCORE_THRESHOLD, settings.RAG_WEAK_MARGIN, "cosine"

    # ---------------------------------------------------------------- 候选生成
    def _dense_chunks(self, db: Session, query: str, k: int) -> list[RetrievedChunk]:
        """纯向量召回：支持 Chroma HNSW owner_id 过滤 + MySQL 行级归属双重校验。"""
        uid = current_search_user_id.get()
        if uid is not None and _CHROMA_OWNER_READY:
            results = vectorstore.similarity_search_with_score(
                query,
                k=k,
                filter={"owner_id": {"$in": [0, int(uid)]}},
            )
        elif uid is not None:
            # 尚未完成 Chroma 元数据全量标记时，拓宽召回并在应用层 + SQL 层严格过滤他人的私有片段
            results = vectorstore.similarity_search_with_score(query, k=max(k * 3, 18))
        else:
            results = vectorstore.similarity_search_with_score(query, k=k)

        chunks: list[RetrievedChunk] = []
        for r, score in results:
            doc = self._convert_to_knowledge_doc(db, r)
            if doc is _TENANT_FILTERED:
                continue
            if doc is None:
                logger.warning(
                    "RAG 命中片段在 MySQL 中找不到对应文档，已跳过（疑似孤儿向量，"
                    "建议清理 Chroma 里对应 id 的向量）：metadata=%s",
                    dict(r.metadata or {}),
                )
                continue
            chunks.append(
                RetrievedChunk(
                    title=doc.title,
                    content=r.page_content,
                    source=doc.source,
                    score=float(1.0 - score),
                    doc_id=r.metadata.get("id"),
                    chunk=r.metadata.get("chunk"),
                )
            )
            if len(chunks) >= k:
                break
        chunks.sort(key=lambda c: c.score, reverse=True)
        return chunks

    def _rrf_fuse(self, dense: list[RetrievedChunk], sparse, rrf_k: int) -> list[dict]:
        from app.services import hybrid_service

        rows: dict[tuple, dict] = {}

        def _key(doc_id, chunk, fallback):
            if doc_id is None:
                return ("fallback", fallback)
            return (doc_id, chunk)

        for rank, chunk in enumerate(dense, start=1):
            row = rows.setdefault(
                _key(chunk.doc_id, chunk.chunk, chunk.content),
                {"chunk": None, "hybrid_doc": None, "rrf": 0.0},
            )
            if row["chunk"] is None:
                row["chunk"] = chunk
            row["rrf"] += hybrid_service.rrf_score(rank, rrf_k)

        for rank, (hybrid_doc, _bm25_score) in enumerate(sparse, start=1):
            row = rows.setdefault(
                _key(hybrid_doc.doc_id, hybrid_doc.chunk, hybrid_doc.vec_id),
                {"chunk": None, "hybrid_doc": None, "rrf": 0.0},
            )
            if row["hybrid_doc"] is None:
                row["hybrid_doc"] = hybrid_doc
            row["rrf"] += hybrid_service.rrf_score(rank, rrf_k)

        return sorted(rows.values(), key=lambda row: row["rrf"], reverse=True)

    def _hybrid_candidates(self, db: Session, query: str, candidate_k: int) -> list[RetrievedChunk]:
        from app.services import hybrid_service

        uid = current_search_user_id.get()
        dense = self._dense_chunks(db, query, settings.RAG_HYBRID_DENSE_K)
        sparse = hybrid_service.bm25_search(query, settings.RAG_HYBRID_SPARSE_K)
        fused = self._rrf_fuse(dense, sparse, settings.RAG_HYBRID_RRF_K)

        doc_cache: dict[int, KnowledgeDocument | None] = {}
        query_vector: list[float] | None = None
        chunks: list[RetrievedChunk] = []
        for row in fused:
            if len(chunks) >= candidate_k:
                break
            chunk = row["chunk"]
            if chunk is not None:
                chunks.append(chunk)
                continue
            hybrid_doc = row["hybrid_doc"]
            assert hybrid_doc is not None
            doc = None
            if hybrid_doc.doc_id is not None:
                if hybrid_doc.doc_id not in doc_cache:
                    doc_cache[hybrid_doc.doc_id] = (
                        db.query(KnowledgeDocument)
                        .filter(KnowledgeDocument.id == hybrid_doc.doc_id)
                        .first()
                    )
                doc = doc_cache[hybrid_doc.doc_id]
                if doc is None:
                    logger.warning(
                        "RAG 混合检索命中片段在 MySQL 中找不到对应文档，已跳过（疑似孤儿向量）："
                        "metadata=%s",
                        {"id": hybrid_doc.doc_id, "title": hybrid_doc.title, "chunk": hybrid_doc.chunk},
                    )
                    continue
                if not _doc_visible_to_user(doc, uid):
                    continue
            score = 0.0
            if hybrid_doc.embedding is not None:
                if query_vector is None:
                    try:
                        query_vector = hybrid_service.embed_query(query)
                    except Exception as exc:  # pragma: no cover - 运行时保护
                        logger.warning("RAG 混合检索补 cosine 分数失败：%s", exc)
                        query_vector = []
                score = hybrid_service.cosine(query_vector, hybrid_doc.embedding)
            chunks.append(
                RetrievedChunk(
                    title=doc.title if doc is not None else hybrid_doc.title,
                    content=hybrid_doc.content,
                    source=doc.source if doc is not None else None,
                    score=float(score),
                    doc_id=hybrid_doc.doc_id,
                    chunk=hybrid_doc.chunk,
                )
            )
        if settings.RAG_HYBRID_EXACT_BYPASS:
            chunks = [
                replace(c, match="exact") if has_exact_hit(query, c.content) else c
                for c in chunks
            ]
        return chunks

    def build_context(self, docs):
        return "\n\n".join(
            f"[知识片段{i}] 标题：{doc.title}\n内容：{doc.content}"
            for i, doc in enumerate(docs, start=1)
        )

    def _check_write_permission(
        self,
        doc: KnowledgeDocument | None,
        knowledge_id: int,
        user_id: int | None,
        is_admin: bool,
    ) -> KnowledgeDocument:
        if not doc:
            raise HTTPException(status_code=404, detail=f"知识库文档不存在，ID: {knowledge_id}")
        if user_id is not None:
            if doc.user_id is None and not is_admin:
                raise HTTPException(
                    status_code=403,
                    detail="系统公共预置知识库文档为只读，不可修改或删除；您可以上传管理自己的私有文档",
                )
            if doc.user_id != user_id and not is_admin:
                raise HTTPException(status_code=404, detail=f"知识库文档不存在，ID: {knowledge_id}")
        elif doc.user_id is not None and not is_admin:
            raise HTTPException(status_code=404, detail=f"知识库文档不存在，ID: {knowledge_id}")
        return doc

    def update_document(
        self,
        db: Session,
        knowledge_id: int,
        title: str | None = None,
        content: str | None = None,
        source: str | None = None,
        user_id: int | None = None,
        is_admin: bool = False,
    ):
        """根据 ID 更新知识库文档（仅允许归属者或管理员操作）。"""
        raw_doc = db.query(KnowledgeDocument).filter(KnowledgeDocument.id == knowledge_id).first()
        doc = self._check_write_permission(raw_doc, knowledge_id, user_id, is_admin)

        if title is not None:
            doc.title = title
        if content is not None:
            doc.content = content
        if source is not None:
            doc.source = source

        try:
            db.flush()
            with _CHROMA_WRITE_LOCK:
                vectorstore._collection.delete(where={"id": knowledge_id})
                self._sync_to_chroma(doc)
            db.commit()
        except Exception as exc:
            db.rollback()
            restored = self._restore_vectors(db, knowledge_id)
            detail = "向量库更新失败，文档修改已回滚。"
            if not restored:
                detail += "向量补偿未成功，请稍后重试或重新索引。"
            logger.warning("知识库更新已回滚（向量写入失败）：%s", exc)
            raise HTTPException(status_code=503, detail=detail) from exc
        db.refresh(doc)
        return doc

    def delete_document(
        self,
        db: Session,
        knowledge_id: int,
        user_id: int | None = None,
        is_admin: bool = False,
    ):
        raw_doc = db.query(KnowledgeDocument).filter(KnowledgeDocument.id == knowledge_id).first()
        doc = self._check_write_permission(raw_doc, knowledge_id, user_id, is_admin)
        try:
            with _CHROMA_WRITE_LOCK:
                vectorstore._collection.delete(where={"id": knowledge_id})
        except Exception as exc:
            logger.warning("向量删除失败，MySQL 文档保留：%s", exc)
            raise HTTPException(status_code=503, detail="向量库删除失败，文档未删除。") from exc
        try:
            db.delete(doc)
            db.commit()
        except Exception as exc:
            db.rollback()
            restored = self._restore_vectors(db, knowledge_id)
            detail = "文档删除失败，MySQL 记录已保留。"
            if not restored:
                detail += "向量补偿未成功，请稍后重试或重新索引。"
            logger.warning("知识库删除已回滚：%s", exc)
            raise HTTPException(status_code=503, detail=detail) from exc
        _invalidate_hybrid_index()
        return {"message": "知识库文档删除成功"}

    def _drop_vectors(self, knowledge_id: int) -> None:
        try:
            with _CHROMA_WRITE_LOCK:
                vectorstore._collection.delete(where={"id": knowledge_id})
        except Exception as exc:
            logger.warning("清理文档向量失败（id=%s）：%s", knowledge_id, exc)

    def _restore_vectors(self, db: Session, knowledge_id: int) -> bool:
        try:
            doc = db.query(KnowledgeDocument).filter(KnowledgeDocument.id == knowledge_id).first()
            self._drop_vectors(knowledge_id)
            if doc is None:
                return True
            self._sync_to_chroma(doc)
            return True
        except Exception as exc:
            logger.warning("向量补偿失败（id=%s）：%s", knowledge_id, exc)
            return False

    def _convert_to_knowledge_doc(self, db: Session, r):
        doc_id = (r.metadata or {}).get("id")
        if doc_id is None:
            return None
        doc = db.query(KnowledgeDocument).filter(KnowledgeDocument.id == doc_id).first()
        if doc is None:
            return None
        uid = current_search_user_id.get()
        if not _doc_visible_to_user(doc, uid):
            return _TENANT_FILTERED
        return doc

    def _sync_to_chroma(self, doc: KnowledgeDocument):
        """把一条知识库文档切分成片段后写入 Chroma，并在 metadata 中记录 owner_id（0=公共，>0=用户私有）。"""
        text = doc.content
        chunks = text_splitter.split_text(text)
        if not chunks:
            return
        ids = [f"{doc.id}_{i}" for i in range(len(chunks))]
        owner_id = int(doc.user_id) if doc.user_id is not None else 0
        metadatas = [
            {"id": doc.id, "title": doc.title, "chunk": i, "owner_id": owner_id}
            for i in range(len(chunks))
        ]
        with _CHROMA_WRITE_LOCK:
            vectorstore.add_texts(
                texts=chunks,
                metadatas=metadatas,
                ids=ids,
            )
        _invalidate_hybrid_index()
