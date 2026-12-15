# -*- coding: utf-8 -*-
"""用户认证接口：邮箱/手机号注册、登录、获取当前用户、修改密码与退出所有设备。"""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import (
    CurrentUser,
    create_access_token,
    default_display_name,
    get_current_user,
    hash_password,
    login_limiter,
    parse_account,
    user_to_current,
    verify_password,
)
from app.models.user import User
from app.schemas.auth import (
    AuthTokenResponse,
    ChangePasswordRequest,
    LoginRequest,
    RegisterRequest,
    UserOut,
)

router = APIRouter(prefix="/auth", tags=["Auth"])


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return (request.client.host if request.client else None) or "unknown"


def _to_user_out(cu: CurrentUser, created_at: datetime | None = None) -> UserOut:
    return UserOut(
        id=cu.id,
        email=cu.email,
        phone=cu.phone,
        display_name=cu.display_name,
        masked_account=cu.masked_account,
        role=cu.role,
        is_demo=cu.is_demo,
        created_at=created_at,
    )


@router.post("/register", response_model=AuthTokenResponse)
def register(body: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    ip = _client_ip(request)
    login_limiter.check(f"reg:{ip}")

    try:
        kind, normalized = parse_account(body.account)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    password = body.password or ""
    if not password.strip() or len(password) < 6:
        raise HTTPException(status_code=400, detail="密码长度至少为 6 位，且不能全为空格")

    existing = (
        db.query(User).filter(User.email == normalized).first()
        if kind == "email"
        else db.query(User).filter(User.phone == normalized).first()
    )
    if existing is not None:
        label = "邮箱" if kind == "email" else "手机号"
        raise HTTPException(status_code=409, detail=f"该{label}已注册，请直接登录")

    display_name = (body.display_name or "").strip() or default_display_name(kind, normalized)
    now = datetime.utcnow()
    user = User(
        email=normalized if kind == "email" else None,
        phone=normalized if kind == "phone" else None,
        display_name=display_name[:64],
        password_hash=hash_password(password),
        role="user",
        is_active=True,
        token_version=1,
        created_at=now,
        last_login_at=now,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        label = "邮箱" if kind == "email" else "手机号"
        raise HTTPException(status_code=409, detail=f"该{label}已注册，请直接登录") from exc
    db.refresh(user)

    token, ttl = create_access_token(user.id, user.token_version)
    cu = user_to_current(user)
    return AuthTokenResponse(
        access_token=token,
        expires_in=ttl,
        user=_to_user_out(cu, user.created_at),
    )


@router.post("/login", response_model=AuthTokenResponse)
def login(body: LoginRequest, request: Request, db: Session = Depends(get_db)):
    ip = _client_ip(request)
    try:
        kind, normalized = parse_account(body.account)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    rate_key = f"login:{ip}:{normalized}"
    login_limiter.check(rate_key)

    user = (
        db.query(User).filter(User.email == normalized).first()
        if kind == "email"
        else db.query(User).filter(User.phone == normalized).first()
    )
    if user is None or not verify_password(body.password, user.password_hash):
        login_limiter.record_failure(rate_key)
        raise HTTPException(status_code=401, detail="账号或密码错误")

    if not user.is_active:
        raise HTTPException(status_code=403, detail="该账号已被停用，请联系管理员")

    login_limiter.clear(rate_key)
    user.last_login_at = datetime.utcnow()
    db.commit()
    db.refresh(user)

    token, ttl = create_access_token(user.id, user.token_version)
    cu = user_to_current(user)
    return AuthTokenResponse(
        access_token=token,
        expires_in=ttl,
        user=_to_user_out(cu, user.created_at),
    )


@router.get("/me", response_model=UserOut)
def get_me(
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    created_at = None
    if current_user.id is not None:
        row = db.query(User).filter(User.id == current_user.id).first()
        if row is not None:
            created_at = row.created_at
    return _to_user_out(current_user, created_at)


@router.post("/change-password", response_model=AuthTokenResponse)
def change_password(
    body: ChangePasswordRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.id is None:
        raise HTTPException(status_code=400, detail="演示模式不支持修改密码")
    user = db.query(User).filter(User.id == current_user.id).first()
    if user is None:
        raise HTTPException(status_code=404, detail="用户不存在")
    if not verify_password(body.old_password, user.password_hash):
        raise HTTPException(status_code=400, detail="原密码错误")
    if not body.new_password.strip() or len(body.new_password) < 6:
        raise HTTPException(status_code=400, detail="新密码长度至少为 6 位")

    user.password_hash = hash_password(body.new_password)
    user.token_version = int(user.token_version or 1) + 1
    db.commit()
    db.refresh(user)

    token, ttl = create_access_token(user.id, user.token_version)
    return AuthTokenResponse(
        access_token=token,
        expires_in=ttl,
        user=_to_user_out(user_to_current(user), user.created_at),
    )


@router.post("/logout-all")
def logout_all_devices(
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """递增 token_version，使该账号在所有已登录设备上的旧令牌立即失效。"""
    if current_user.id is not None:
        user = db.query(User).filter(User.id == current_user.id).first()
        if user is not None:
            user.token_version = int(user.token_version or 1) + 1
            db.commit()
    return {"ok": True}
