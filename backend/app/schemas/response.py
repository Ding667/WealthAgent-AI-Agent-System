"""统一响应模型 —— 所有 API 返回 {code, message, data} 格式。"""
from typing import Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class ApiResponse(BaseModel, Generic[T]):
    """通用响应包装。

    success: ApiResponse(code=200, message="ok", data=payload)
    error:   ApiResponse(code=404, message="not found", data=None)
    """
    code: int
    message: str
    data: T | None = None
