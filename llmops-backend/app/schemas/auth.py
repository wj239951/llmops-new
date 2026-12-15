# -*- coding: utf-8 -*-
"""多用户注册、登录与当前用户信息数据结构。"""
from datetime import datetime
from pydantic import BaseModel, Field


class RegisterRequest(BaseModel):
    account: str = Field(..., max_length=191, description="注册邮箱或手机号")
    password: str = Field(..., max_length=128, description="登录密码（至少 6 位）")
    display_name: str | None = Field(default=None, max_length=64, description="可选显示昵称")


class LoginRequest(BaseModel):
    account: str = Field(..., max_length=191, description="注册邮箱或手机号")
    password: str = Field(..., max_length=128, description="登录密码")


class ChangePasswordRequest(BaseModel):
    old_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=6, max_length=128)


class UserOut(BaseModel):
    id: int | None
    email: str | None = None
    phone: str | None = None
    display_name: str
    masked_account: str
    role: str = "user"
    is_demo: bool = False
    created_at: datetime | None = None


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut
