"""Workflow API：Agent 工作流管理端点。

Phase 10-18 v2：WorkflowEngine 企业级编排引擎。
"""
from fastapi import APIRouter, Depends, HTTPException

from app.db.models import User
from app.core.security import get_current_user
from app.core.logger import get_logger
from app.services.workflow_engine import get_workflow_engine

logger = get_logger(__name__)
router = APIRouter()

# ---- 引擎单例（延迟加载，get_workflow_engine 内置单例） ----
_engine = None


def _get_engine():
    """获取 WorkflowEngine 单例。"""
    global _engine
    if _engine is None:
        _engine = get_workflow_engine()
    return _engine


# ============================================================
# GET /api/workflows — 查询工作流列表
# ============================================================
@router.get("/workflows")
def api_list_workflows(
    current_user: User = Depends(get_current_user),
):
    """列出所有工作流（含旧版 + 新版）。"""
    # 新版列表（按 user_id 过滤）
    result = _get_engine().list_workflows(user_id=current_user.id)
    # 同时查询旧版（无 user_id 的兼容数据）
    from app.services.workflow_service import list_workflows as old_list
    old_result = old_list()
    # 合并去重
    seen_ids = {w["id"] for w in result}
    for w in old_result:
        if w["id"] not in seen_ids:
            result.append({
                "id": w["id"],
                "name": w["name"],
                "description": w.get("description", ""),
                "user_id": None,
                "status": "active" if w.get("enabled") else "archived",
                "nodes_count": w.get("steps_count", 0),
                "created_at": w.get("created_at"),
            })
    return {"workflows": result}


# ============================================================
# POST /api/workflows — 创建工作流
# ============================================================
@router.post("/workflows", status_code=201)
def api_create_workflow(
    payload: dict,
    current_user: User = Depends(get_current_user),
):
    """创建新工作流（节点式）。

    Body: {name, nodes: [{node_type, node_name, config?, order?}],
           description?, status?}

    节点类型: planner / tool / rag / llm / reflection
    """
    name = payload.get("name", "").strip()
    description = payload.get("description", "")
    nodes = payload.get("nodes")

    if not name:
        raise HTTPException(status_code=400, detail="name 不能为空")

    # 新版 nodes 模式
    if nodes is not None:
        if not isinstance(nodes, list) or len(nodes) == 0:
            raise HTTPException(status_code=400, detail="nodes 必须是非空数组")
        valid_types = {"planner", "tool", "rag", "llm", "reflection"}
        for i, node in enumerate(nodes):
            if not isinstance(node, dict):
                raise HTTPException(status_code=400, detail=f"nodes[{i}] 必须是对象")
            if "node_type" not in node:
                raise HTTPException(status_code=400, detail=f"nodes[{i}] 缺少 node_type")
            if node["node_type"] not in valid_types:
                raise HTTPException(
                    status_code=400,
                    detail=f"nodes[{i}].node_type 不合法: {node['node_type']}"
                           f"（仅支持 {valid_types}）")

        result = _get_engine().create_workflow(
            name=name,
            nodes=nodes,
            user_id=current_user.id,
            description=description,
            status=payload.get("status", "active"),
        )
        if result is None:
            raise HTTPException(status_code=400, detail=f"创建失败（名称可能重复: {name}）")
        return result

    # 旧版 steps 模式（向后兼容）
    steps = payload.get("steps")
    if isinstance(steps, list) and len(steps) > 0:
        from app.services.workflow_service import register_workflow
        for i, step in enumerate(steps):
            if "agent" not in step:
                raise HTTPException(status_code=400, detail=f"steps[{i}] 缺少 agent")
            if "task" not in step:
                raise HTTPException(status_code=400, detail=f"steps[{i}] 缺少 task")

        result = register_workflow(
            name=name, steps=steps,
            description=description,
            enabled=payload.get("enabled", True),
        )
        if result is None:
            raise HTTPException(status_code=400, detail=f"创建失败（名称可能重复: {name}）")
        return result

    raise HTTPException(status_code=400, detail="nodes 或 steps 必须是非空数组")


# ============================================================
# GET /api/workflows/{workflow_id} — 查询工作流详情
# ============================================================
@router.get("/workflows/{workflow_id}")
def api_get_workflow(
    workflow_id: int,
    current_user: User = Depends(get_current_user),
):
    """获取工作流详情（含节点列表）。"""
    wf = _get_engine().get_workflow(workflow_id)
    if wf is not None and wf.get("nodes"):
        return wf
    # 回退旧版
    from app.services.workflow_service import get_workflow as old_get
    from app.services.workflow_service import get_workflow_with_nodes
    wf = get_workflow_with_nodes(workflow_id) or old_get(workflow_id)
    if wf is None:
        raise HTTPException(status_code=404, detail=f"工作流不存在: id={workflow_id}")
    return wf


# ============================================================
# POST /api/workflows/{workflow_id}/run — 执行工作流
# ============================================================
@router.post("/workflows/{workflow_id}/run")
def api_run_workflow(
    workflow_id: int,
    payload: dict | None = None,
    current_user: User = Depends(get_current_user),
):
    """执行工作流（自动选择引擎）。

    Body: {query, stop_on_failure?}
    """
    payload = payload or {}
    query = payload.get("query", "").strip()

    if not query:
        raise HTTPException(status_code=400, detail="query 不能为空")

    # 尝试新版引擎
    wf = _get_engine().get_workflow(workflow_id)
    if wf and wf.get("nodes"):
        if wf.get("status", "active") != "active":
            raise HTTPException(status_code=400, detail="该工作流非活跃状态")

        result = _get_engine().run(
            workflow_id=workflow_id,
            input_data={"query": query},
            user_id=current_user.id,
        )
        if result is None:
            raise HTTPException(status_code=500, detail="工作流执行失败")
        return result

    # 回退旧版引擎
    from app.services.workflow_service import get_workflow as old_get
    from app.services.workflow_service import execute_workflow

    wf_old = old_get(workflow_id)
    if wf_old is None:
        raise HTTPException(status_code=404, detail=f"工作流不存在: id={workflow_id}")
    if not wf_old.get("enabled"):
        raise HTTPException(status_code=400, detail="该工作流已禁用")

    stop_on_failure = payload.get("stop_on_failure", False)
    result = execute_workflow(
        workflow_id=workflow_id,
        query=query,
        user_id=current_user.id,
        stop_on_failure=stop_on_failure,
    )
    if result is None:
        raise HTTPException(status_code=500, detail="工作流执行失败")
    return result


# ============================================================
# 执行记录查询
# ============================================================
@router.get("/workflows/executions/{execution_id}")
def api_get_workflow_execution(
    execution_id: int,
    current_user: User = Depends(get_current_user),
):
    """查询执行状态（用户隔离）。"""
    result = _get_engine().get_execution(execution_id, user_id=current_user.id)
    if result is None:
        raise HTTPException(status_code=404, detail=f"执行记录不存在: id={execution_id}")
    return result


@router.get("/workflows/executions")
def api_list_workflow_executions(
    limit: int = 20,
    current_user: User = Depends(get_current_user),
):
    """列出当前用户的工作流执行历史。"""
    result = _get_engine().list_executions(user_id=current_user.id, limit=limit)
    return {"executions": result}
