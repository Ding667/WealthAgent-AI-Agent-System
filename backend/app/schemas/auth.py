"""Auth 相关 Pydantic schema。"""
from pydantic import BaseModel, Field


class AuthRequest(BaseModel):
    """登录/注册请求体。"""
    username: str
    password: str


class UserBrief(BaseModel):
    """用户简要信息（嵌套在 token 响应中）。"""
    id: int
    username: str
    roles: list[str] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class RegisterOut(BaseModel):
    """注册成功响应。"""
    message: str
    id: int
    username: str


class LoginOut(BaseModel):
    """登录成功响应。"""
    message: str
    token: str
    user: UserBrief
