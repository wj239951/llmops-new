# 知识库文档 API 路由（支持公共基座只读共享 + 用户私有文档隔离）。
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, Response, UploadFile
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from app.core.database import get_db
from app.core.security import CurrentUser, get_current_user
from app.schemas.knowledge import KnowledgeCreate, KnowledgeOut, KnowledgePage, KnowledgeUpdate
from app.services.file_parser import parse_file
from app.services.rag_service import RAGService

router = APIRouter(prefix="/knowledge", tags=["Knowledge"])
service = RAGService()


@router.post("", response_model=KnowledgeOut)
def create_document(
    data: KnowledgeCreate,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    return service.add_document(
        db,
        data.title,
        data.content,
        data.source,
        user_id=current_user.id,
    )


@router.post("/upload", response_model=KnowledgeOut)
async def upload_file(
    request: Request,
    file: UploadFile = File(...),
    title: str | None = None,
    current_user: CurrentUser = Depends(get_current_user),
):
    """上传文件，解析内容后在工作线程池写入知识库与向量库，不阻塞主事件循环。"""
    try:
        content = await parse_file(file)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"文件解析失败: {str(e)}")

    doc_title = title or file.filename
    fname = file.filename
    uid = current_user.id

    def _save_in_worker():
        provider = request.app.dependency_overrides.get(get_db, get_db)
        gen = provider()
        worker_db = next(gen)
        try:
            return service.add_document(
                worker_db,
                doc_title,
                content,
                source=fname,
                user_id=uid,
            )
        finally:
            try:
                next(gen)
            except StopIteration:
                pass

    return await run_in_threadpool(_save_in_worker)


@router.get("", response_model=list[KnowledgeOut])
def list_documents(
    response: Response,
    page: int = Query(1, ge=1, description="页码，从 1 开始"),
    page_size: int = Query(100, ge=1, le=500, description="每页条数"),
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """分页返回当前用户可见文档（自身私有 + 系统公共基座）。"""
    total = service.count_documents(db, user_id=current_user.id)
    rows = service.list_documents(
        db,
        offset=(page - 1) * page_size,
        limit=page_size,
        user_id=current_user.id,
    )
    response.headers["X-Total-Count"] = str(total)
    response.headers["X-Page"] = str(page)
    response.headers["X-Page-Size"] = str(page_size)
    return rows


@router.get("/paged", response_model=KnowledgePage)
def list_documents_paged(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """分页对象版列表：items + total，前端表格直接用。"""
    total = service.count_documents(db, user_id=current_user.id)
    rows = service.list_documents(
        db,
        offset=(page - 1) * page_size,
        limit=page_size,
        user_id=current_user.id,
    )
    return {"items": rows, "total": total, "page": page, "page_size": page_size}


@router.put("/{knowledge_id}", response_model=KnowledgeOut)
def update_document(
    knowledge_id: int,
    data: KnowledgeUpdate,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    return service.update_document(
        db,
        knowledge_id,
        data.title,
        data.content,
        data.source,
        user_id=current_user.id,
        is_admin=current_user.is_admin,
    )


@router.delete("/{knowledge_id}")
def delete_document(
    knowledge_id: int,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    return service.delete_document(
        db,
        knowledge_id,
        user_id=current_user.id,
        is_admin=current_user.is_admin,
    )
