# Prompt 业务逻辑，包括新增、查询、修改、删除（支持公共只读模板 + 用户私有模板隔离）。
from fastapi import HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session
from app.models.prompt import Prompt
from app.schemas.prompt import PromptCreate, PromptUpdate


class PromptService:
    @staticmethod
    def _owner_clause(user_id: int | None):
        return Prompt.user_id.is_(None) if user_id is None else (Prompt.user_id == user_id)

    def create(self, db: Session, data: PromptCreate, user_id: int | None = None) -> Prompt:
        dup = (
            db.query(Prompt)
            .filter(self._owner_clause(user_id), Prompt.name == data.name)
            .first()
        )
        if dup is not None:
            raise HTTPException(status_code=409, detail=f"已存在同名 Prompt 模板「{data.name}」")
        prompt = Prompt(**data.model_dump(), user_id=user_id)
        db.add(prompt)
        db.commit()
        db.refresh(prompt)
        return prompt

    def list(self, db: Session, user_id: int | None = None):
        if user_id is None:
            return (
                db.query(Prompt)
                .filter(Prompt.user_id.is_(None))
                .order_by(Prompt.id.desc())
                .all()
            )
        return (
            db.query(Prompt)
            .filter(or_(Prompt.user_id.is_(None), Prompt.user_id == user_id))
            .order_by(Prompt.user_id.is_(None).asc(), Prompt.id.desc())
            .all()
        )

    def get(self, db: Session, prompt_id: int, user_id: int | None = None) -> Prompt | None:
        q = db.query(Prompt).filter(Prompt.id == prompt_id)
        if user_id is None:
            q = q.filter(Prompt.user_id.is_(None))
        else:
            q = q.filter(or_(Prompt.user_id.is_(None), Prompt.user_id == user_id))
        return q.first()

    def update(
        self,
        db: Session,
        prompt_id: int,
        data: PromptUpdate,
        user_id: int | None = None,
        is_admin: bool = False,
    ) -> Prompt | None:
        prompt = db.query(Prompt).filter(Prompt.id == prompt_id).first()
        if not prompt:
            return None
        if user_id is not None:
            if prompt.user_id is None and not is_admin:
                raise HTTPException(
                    status_code=403,
                    detail="系统公共预置 Prompt 模板为只读，您可以新建属于自己的私有模板",
                )
            if prompt.user_id != user_id and not is_admin:
                return None
        elif prompt.user_id is not None and not is_admin:
            return None

        updates = data.model_dump(exclude_unset=True)
        new_name = updates.get("name")
        if new_name and new_name != prompt.name:
            dup = (
                db.query(Prompt)
                .filter(
                    self._owner_clause(prompt.user_id),
                    Prompt.name == new_name,
                    Prompt.id != prompt.id,
                )
                .first()
            )
            if dup is not None:
                raise HTTPException(status_code=409, detail=f"已存在同名 Prompt 模板「{new_name}」")

        for key, value in updates.items():
            setattr(prompt, key, value)
        db.commit()
        db.refresh(prompt)
        return prompt

    def delete(
        self,
        db: Session,
        prompt_id: int,
        user_id: int | None = None,
        is_admin: bool = False,
    ) -> bool:
        prompt = db.query(Prompt).filter(Prompt.id == prompt_id).first()
        if not prompt:
            return False
        if user_id is not None:
            if prompt.user_id is None and not is_admin:
                raise HTTPException(
                    status_code=403,
                    detail="系统公共预置 Prompt 模板为只读，不可删除",
                )
            if prompt.user_id != user_id and not is_admin:
                return False
        elif prompt.user_id is not None and not is_admin:
            return False

        db.delete(prompt)
        db.commit()
        return True
