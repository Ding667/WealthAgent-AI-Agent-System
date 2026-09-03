"""用户端自定义 Tool 管理接口。

让普通用户也能添加 / 管理自己的自定义工具（webhook 工具），
复用 lifecycle 层的 create / update / delete / list 能力。
内置 Tool 仅允许切换启停状态，自定义 Tool 支持完整编辑。
"""
from fastapi import APIRouter, Depends, HTTPException

from app.db.models import User
from app.core.security import get_current_user
from app.schemas.response import ApiResponse
from app.services.tools.lifecycle import (
    list_tool_metadata,
    get_tool_state,
    create_custom_tool,
    update_custom_tool,
    set_tool_status,
    delete_tool,
)

router = APIRouter()


@router.get("/tools")
def list_my_tools(current_user: User = Depends(get_current_user)):
    """列出当前可用的内置与自定义 Tool；逻辑删除项不返回。"""
    tools = list_tool_metadata()
    return ApiResponse(code=200, message="ok", data={"tools": tools, "total": len(tools)})


@router.post("/tools")
def create_my_tool(body: dict, current_user: User = Depends(get_current_user)):
    """创建自定义 Tool（webhook 工具）。"""
    try:
        result = create_custom_tool(body, updated_by=current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ApiResponse(code=200, message="ok", data=result)


@router.put("/tools/{tool_name}")
def update_my_tool(tool_name: str, body: dict, current_user: User = Depends(get_current_user)):
    """更新自定义 Tool；内置 Tool 仅允许修改生命周期状态。"""
    state = get_tool_state(tool_name)
    if not state["exists"]:
        raise HTTPException(status_code=404, detail="Tool 不存在")
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="请求体必须是对象")

    try:
        if state["builtin"]:
            if set(body) != {"status"}:
                raise ValueError("内置 Tool 仅支持修改状态")
            result = set_tool_status(tool_name, body["status"], updated_by=current_user.id)
        else:
            result = update_custom_tool(tool_name, body, updated_by=current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ApiResponse(code=200, message="ok", data=result)


@router.delete("/tools/{tool_name}")
def delete_my_tool(tool_name: str, current_user: User = Depends(get_current_user)):
    """逻辑删除自定义或内置 Tool，不物理删除配置记录。"""
    state = get_tool_state(tool_name)
    if not state["exists"]:
        raise HTTPException(status_code=404, detail="Tool 不存在")
    if state["status"] == "deleted":
        return ApiResponse(code=200, message="ok", data={
            "name": tool_name, "status": "deleted", "deleted": True,
        })

    try:
        result = delete_tool(tool_name, deleted_by=current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return ApiResponse(code=200, message="ok", data={**result, "deleted": True})
