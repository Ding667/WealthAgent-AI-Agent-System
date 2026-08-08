"""User 接口层：仅负责 HTTP 请求/响应，数据库操作委托给 service 层。"""
from fastapi import APIRouter

from app.services.user_service import create_user, get_user, get_users
from app.core.exceptions import BusinessException
from app.schemas.user import UserOut
from app.schemas.response import ApiResponse

router = APIRouter()


@router.post("/users", response_model=ApiResponse[UserOut])
def create_new_user(username: str):
    """创建新用户。

    示例: POST /api/users?username=zhangsan
    """
    user, _status = create_user(username=username)
    if _status == "exists":
        raise BusinessException(code=40901, message="user already exists", status_code=409)
    return ApiResponse(code=200, message="ok", data=user)


@router.get("/users/{user_id}", response_model=ApiResponse[UserOut])
def get_one_user(user_id: int):
    """查询单个用户。

    示例: GET /api/users/1
    """
    user = get_user(user_id=user_id)
    if user is None:
        raise BusinessException(code=40401, message="user not found", status_code=404)
    return ApiResponse(code=200, message="ok", data=user)


@router.get("/users", response_model=ApiResponse[list[UserOut]])
def list_users():
    """获取所有用户。

    示例: GET /api/users
    """
    users = get_users()
    return ApiResponse(code=200, message="ok", data=users)
