"""User-related Pydantic schemas."""
from pydantic import BaseModel, Field
from uuid import UUID  # 🌟 新增导入 UUID
from typing import Union  # 🌟 新增导入 Union


class LoginRequest(BaseModel):
    email: str = Field(..., max_length=255)
    password: str = Field(..., min_length=1)


class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    email: str = Field(..., max_length=255)
    password: str = Field(..., min_length=6)


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: "UserInfo"


class UserInfo(BaseModel):
    id: Union[UUID, str]  # 🌟 修改这里：允许接收 UUID 对象或字符串
    name: str
    email: str
    role: str
    quota_limit: int
    is_approved: bool

    class Config:
        from_attributes = True


class ApprovalUserInfo(BaseModel):
    id: Union[UUID, str]
    name: str
    email: str
    role: str
    created_at: str

    class Config:
        from_attributes = True
