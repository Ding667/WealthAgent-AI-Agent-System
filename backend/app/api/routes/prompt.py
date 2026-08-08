"""Prompt 管理 API：企业级 Prompt 版本化管理。

Phase 10-20 v2 新增:
    - GET  /api/prompts/{name}/latest  获取最新版本
    - POST /api/prompts/{name}/render  渲染模板
    - POST /api/prompts/{name}/publish 发布 prompt
    - 支持 template / variables / status 字段
"""
from fastapi import APIRouter, Depends, HTTPException

from app.db.models import User
from app.core.security import get_current_user
from app.core.logger import get_logger
from app.services.prompt_service import (
    # 旧版兼容
    get_active_prompt,
    create_prompt,
    update_prompt,
    rollback_prompt,
    list_prompts,
    get_prompt_detail,
    # v2 新增
    create_prompt_v2,
    get_prompt,
    get_latest_prompt,
    render_prompt,
    publish_prompt,
    archive_prompt,
    list_all_prompts,
    list_prompt_versions,
)

logger = get_logger(__name__)
router = APIRouter()


# ============================================================
# GET /api/prompts — 列出 prompt
# ============================================================
@router.get("/prompts")
def api_list_prompts(
    name: str | None = None,
    status: str | None = None,
    current_user: User = Depends(get_current_user),
):
    """列出所有 prompt 模板。

    Query params:
        name:   按名称过滤
        status: 按状态过滤 (active/draft/archived)
    """
    result = list_all_prompts(status=status)
    if result is None:
        raise HTTPException(status_code=500, detail="查询 prompt 列表失败")
    # 按 name 二次过滤
    if name:
        result = [r for r in result if r["name"] == name]
    return {"prompts": result}


# ============================================================
# GET /api/prompts/{name}/latest — 获取最新版本
# ============================================================
@router.get("/prompts/{name}/latest")
def api_get_latest_prompt(
    name: str,
    current_user: User = Depends(get_current_user),
):
    """获取指定 name 的最新版本 prompt（不限状态）。"""
    result = get_latest_prompt(name)
    if result is None:
        raise HTTPException(status_code=404,
                            detail=f"未找到 prompt: {name}")
    return result


# ============================================================
# GET /api/prompts/{name}/versions — 版本历史
# ============================================================
@router.get("/prompts/{name}/versions")
def api_list_prompt_versions(
    name: str,
    current_user: User = Depends(get_current_user),
):
    """列出指定 prompt 的所有版本历史。"""
    result = list_prompt_versions(name)
    if result is None:
        raise HTTPException(status_code=500, detail="查询版本历史失败")
    return {"name": name, "versions": result}


# ============================================================
# GET /api/prompts/active/{name} — 获取激活 prompt 文本（兼容旧版）
# ============================================================
@router.get("/prompts/active/{name}")
def api_get_active_prompt(
    name: str,
    current_user: User = Depends(get_current_user),
):
    """获取指定 name 当前激活 prompt 的完整内容。"""
    prompt_text = get_active_prompt(name)
    if prompt_text is None:
        raise HTTPException(status_code=404,
                            detail=f"未找到激活的 prompt: {name}")
    return {"name": name, "system_prompt": prompt_text}


# ============================================================
# GET /api/prompts/{prompt_id} — 获取详情
# ============================================================
@router.get("/prompts/{prompt_id}")
def api_get_prompt_detail(
    prompt_id: int,
    current_user: User = Depends(get_current_user),
):
    """获取单个 prompt 的完整信息。"""
    result = get_prompt_detail(prompt_id)
    if result is None:
        raise HTTPException(status_code=404,
                            detail=f"prompt 不存在: id={prompt_id}")
    return result


# ============================================================
# POST /api/prompts — 创建 prompt (v2)
# ============================================================
@router.post("/prompts", status_code=201)
def api_create_prompt(
    payload: dict,
    current_user: User = Depends(get_current_user),
):
    """创建新的 prompt 模板。

    Body (v2):
        {name, template, description?, status?, variables?, activate?}

    Body (旧版兼容):
        {name, system_prompt, description?, activate?}
    """
    name = payload.get("name", "").strip()
    template = payload.get("template") or payload.get("system_prompt", "")
    template = template.strip()
    description = payload.get("description", "")
    status = payload.get("status", "draft")
    variables = payload.get("variables")
    activate = payload.get("activate", False)

    if not name or not template:
        raise HTTPException(status_code=400,
                            detail="name 和 template/system_prompt 不能为空")

    result = create_prompt_v2(
        name=name,
        template=template,
        description=description,
        status=status,
        variables=variables,
        activate=activate,
    )
    if result is None:
        raise HTTPException(status_code=500, detail="创建 prompt 失败")
    return result


# ============================================================
# PUT /api/prompts/{prompt_id} — 更新
# ============================================================
@router.put("/prompts/{prompt_id}")
def api_update_prompt(
    prompt_id: int,
    payload: dict,
    current_user: User = Depends(get_current_user),
):
    """更新现有 prompt 内容。

    Body: {system_prompt?, description?}
    """
    system_prompt = payload.get("system_prompt")
    description = payload.get("description")

    if system_prompt is None and description is None:
        raise HTTPException(status_code=400,
                            detail="至少需要提供 system_prompt 或 description")

    result = update_prompt(
        prompt_id=prompt_id,
        system_prompt=system_prompt,
        description=description,
    )
    if result is None:
        raise HTTPException(status_code=404,
                            detail=f"prompt 不存在: id={prompt_id}")
    return result


# ============================================================
# POST /api/prompts/{name}/render — 渲染模板
# ============================================================
@router.post("/prompts/{name}/render")
def api_render_prompt(
    name: str,
    payload: dict,
    current_user: User = Depends(get_current_user),
):
    """渲染 Prompt 模板。

    Body: {variables: {key: value, ...}, version?}
    """
    variables = payload.get("variables", {})
    version = payload.get("version")

    result = render_prompt(name=name, variables=variables, version=version)
    if result is None:
        raise HTTPException(status_code=404,
                            detail=f"未找到 prompt: {name}")
    return {
        "name": name,
        "version": version,
        "variables": variables,
        "rendered": result,
    }


# ============================================================
# POST /api/prompts/{name}/publish — 发布
# ============================================================
@router.post("/prompts/{name}/publish")
def api_publish_prompt(
    name: str,
    payload: dict | None = None,
    current_user: User = Depends(get_current_user),
):
    """发布 Prompt：将指定版本设为 active，其他版本归档。

    Body (可选): {version: int}  — 指定发布版本（默认最新）
    """
    payload = payload or {}
    version = payload.get("version")

    result = publish_prompt(name=name, version=version)
    if result is None:
        raise HTTPException(status_code=404,
                            detail=f"未找到可发布的 prompt: {name}")
    return result


# ============================================================
# POST /api/prompts/{name}/archive — 归档
# ============================================================
@router.post("/prompts/{name}/archive")
def api_archive_prompt(
    name: str,
    current_user: User = Depends(get_current_user),
):
    """归档当前 active 版本。"""
    result = archive_prompt(name=name)
    if result is None:
        raise HTTPException(status_code=404,
                            detail=f"未找到 active prompt: {name}")
    return result


# ============================================================
# POST /api/prompts/{prompt_id}/activate — 激活（旧版兼容）
# ============================================================
@router.post("/prompts/{prompt_id}/activate")
def api_activate_prompt(
    prompt_id: int,
    current_user: User = Depends(get_current_user),
):
    """激活指定 prompt 版本。"""
    prompt = get_prompt_detail(prompt_id)
    if prompt is None:
        raise HTTPException(status_code=404,
                            detail=f"prompt 不存在: id={prompt_id}")

    result = rollback_prompt(name=prompt["name"], version=prompt["version"])
    if result is None:
        raise HTTPException(status_code=500, detail="激活 prompt 失败")
    return result
