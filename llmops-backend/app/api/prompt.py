# Prompt API 路由（支持公共预置只读 + 用户私有隔离）。
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.security import CurrentUser, get_current_user
from app.schemas.prompt import PromptCreate, PromptOut, PromptUpdate
from app.services.prompt_service import PromptService

router = APIRouter(prefix="/prompts", tags=["Prompts"])
service = PromptService()


@router.post("", response_model=PromptOut)
def create_prompt(
    data: PromptCreate,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    return service.create(db, data, user_id=current_user.id)


@router.get("", response_model=list[PromptOut])
def list_prompts(
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    return service.list(db, user_id=current_user.id)


@router.put("/{prompt_id}", response_model=PromptOut)
def update_prompt(
    prompt_id: int,
    data: PromptUpdate,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    prompt = service.update(
        db,
        prompt_id,
        data,
        user_id=current_user.id,
        is_admin=current_user.is_admin,
    )
    if not prompt:
        raise HTTPException(status_code=404, detail="Prompt not found")
    return prompt


@router.delete("/{prompt_id}")
def delete_prompt(
    prompt_id: int,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    if not service.delete(
        db,
        prompt_id,
        user_id=current_user.id,
        is_admin=current_user.is_admin,
    ):
        raise HTTPException(status_code=404, detail="Prompt not found")
    return {"success": True}
