"""Agent 服务：DeepSeek Function Calling 工具调用框架。

agent_loop           — 纯工具调用（不含 RAG）
agent_loop_with_rag  — 工具调用 + RAG 上下文融合（供 chat 使用）
"""
import json
import time

import requests

from app.core.config import settings
from app.core.logger import get_logger
from app.services.tools import TOOL_DEFINITIONS, TOOL_REGISTRY, tool_manager
from app.services.rag_service import build_context
from app.services.prompt_service import DEFAULT_PROMPTS, get_active_prompt
from app.services.security_service import check_tool_permission

logger = get_logger(__name__)


def _call_deepseek(messages: list[dict], with_tools: bool = True) -> dict:
    """调用 DeepSeek Chat API（支持 function calling）。

    Args:
        messages:   对话消息列表
        with_tools: 是否附带工具定义

    Returns:
        API 原始响应 JSON（choices/message/usage）
    """
    payload = {
        "model": settings.DEEPSEEK_MODEL,
        "messages": messages,
    }
    if with_tools:
        payload["tools"] = TOOL_DEFINITIONS

    logger.info("[agent] deepseek request: messages=%d tools=%s", len(messages), with_tools)

    try:
        response = requests.post(
            f"{settings.DEEPSEEK_BASE_URL}/chat/completions",
            headers={
                "Authorization": f"Bearer {settings.DEEPSEEK_API_KEY}",
                "Content-Type": "application/json",
            },
            json=payload,
            proxies={"http": None, "https": None},
            timeout=(10.0, 60.0),
        )
        response.raise_for_status()
    except requests.RequestException as e:
        logger.error("[agent] deepseek request failed: error=%s", e)
        try:
            from app.monitoring.metrics import track_llm
            track_llm(settings.DEEPSEEK_MODEL, "error")
        except Exception:
            pass
        raise

    # 成功
    try:
        from app.monitoring.metrics import track_llm
        track_llm(settings.DEEPSEEK_MODEL, "success")
    except Exception:
        pass

    return response.json()


def _execute_tool(name: str, arguments: dict, user_level: str = "basic") -> dict:
    """执行单个工具调用。

    Args:
        name:       工具函数名（必须在 TOOL_REGISTRY 中）
        arguments:  工具参数（JSON 解析后的 dict）
        user_level: 用户等级（用于权限检查）

    Returns:
        工具执行结果 dict，失败时返回 {"error": "..."}
    """
    # 安全: 权限检查
    if not check_tool_permission(user_level, name):
        logger.warning("[agent] tool permission denied: level=%s tool=%s", user_level, name)
        return {"error": f"权限不足: 当前等级 {user_level} 无法使用工具 {name}"}

    func = TOOL_REGISTRY.get(name)
    if not func:
        return {"error": f"未知工具: {name}"}

    try:
        logger.info("[agent] executing tool: %s args=%s", name, arguments)
        result = func(**arguments)
        logger.info("[agent] tool result: %s -> %s", name, json.dumps(result, ensure_ascii=False)[:120])
        # 成功指标
        try:
            from app.monitoring.metrics import track_tool
            track_tool(name, "success")
        except Exception:
            pass
        return result
    except TypeError as e:
        # 参数错误指标
        try:
            from app.monitoring.metrics import track_tool
            track_tool(name, "error")
        except Exception:
            pass
        return {"error": f"参数错误: {e}"}
    except Exception as e:
        logger.error("[agent] tool execution failed: %s error=%s", name, e)
        try:
            from app.monitoring.metrics import track_tool
            track_tool(name, "error")
        except Exception:
            pass
        return {"error": str(e)}


def _agent_loop_core(
    system_prompt: str,
    user_content: str,
    user_id: int,
    history_messages: list[dict] | None = None,
    user_level: str = "basic",
) -> dict:
    """Agent 核心循环：给定 system prompt 和 user content，执行工具调用。

    Args:
        system_prompt:    系统提示词
        user_content:     用户消息内容
        user_id:          用户 ID（日志用）
        history_messages: 历史对话消息列表
        user_level:       用户等级（工具权限用）

    Returns:
        {answer, tool_calls, usage}
    """
    logger.info("[agent] loop core start: user_id=%d user_len=%d history=%d",
                user_id, len(user_content), len(history_messages or []))

    # 构建完整 messages 列表: system → history → current user
    messages = [
        {"role": "system", "content": system_prompt},
    ]

    # 注入历史对话（如果提供）
    if history_messages:
        # 在 system 和当前 user 之间插入一条提示，标记历史开始
        messages.append({
            "role": "system",
            "content": "以下是你们之前的历史对话，请参考历史上下文来理解用户当前的问题：",
        })
        messages.extend(history_messages)

    messages.append({"role": "user", "content": user_content})

    resp1 = _call_deepseek(messages)
    choice = resp1["choices"][0]
    msg = choice["message"]
    finish_reason = choice.get("finish_reason")
    usage = resp1.get("usage", {})

    tool_calls = []
    total_usage = dict(usage)

    if finish_reason == "tool_calls" or msg.get("tool_calls"):
        raw_tool_calls = msg.get("tool_calls", [])
        logger.info("[agent] detected %d tool call(s)", len(raw_tool_calls))

        messages.append(msg)

        for tc in raw_tool_calls:
            tool_name = tc["function"]["name"]
            try:
                tool_args = json.loads(tc["function"]["arguments"])
            except json.JSONDecodeError:
                tool_args = {}

            tool_args["user_id"] = user_id
            tool_result = _execute_tool(tool_name, tool_args, user_level)
            tool_calls.append({
                "name": tool_name,
                "args": tool_args,
                "result": tool_result,
            })

            messages.append({
                "role": "tool",
                "tool_call_id": tc["id"],
                "content": json.dumps(tool_result, ensure_ascii=False),
            })

        resp2 = _call_deepseek(messages)
        choice2 = resp2["choices"][0]
        final_content = choice2["message"].get("content", "")
        usage2 = resp2.get("usage", {})

        for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
            total_usage[k] = total_usage.get(k, 0) + usage2.get(k, 0)
    else:
        final_content = msg.get("content", "")

    logger.info("[agent] loop core end: tool_calls=%d answer_len=%d tokens=%s",
                len(tool_calls), len(final_content), total_usage)

    return {
        "answer": final_content,
        "tool_calls": tool_calls,
        "usage": total_usage,
    }


def agent_loop(user_id: int, query: str) -> dict:
    """Agent 主循环：纯工具调用（不含 RAG 上下文）。

    供单独测试工具调用逻辑使用。
    """
    return _agent_loop_core(
        system_prompt=get_active_prompt("agent_tool") or DEFAULT_PROMPTS["agent_tool"]["system_prompt"],
        user_content=query,
        user_id=user_id,
    )


def agent_loop_with_rag(user_id: int, query: str, history_messages: list[dict] | None = None, user_level: str = "basic") -> dict:
    """Agent + RAG 融合循环：Memory + 知识库 + 工具调用 + 历史对话。

    供 chat.py / chat_stream.py 使用，一站完成：
        1. RAG 上下文构建（记忆 + 知识库向量检索）
        2. 工具调用判断与执行
        3. 最终回答生成

    Args:
        user_id:          用户 ID
        query:            用户问题
        history_messages: 历史对话消息列表（最近N轮），用于多轮对话理解

    Returns:
        {answer, tool_calls, usage} — 与 agent_loop 同构
    """
    logger.info("[agent] loop_with_rag start: user_id=%d query=%s history=%d",
                user_id, query[:60], len(history_messages or []))

    # ---- 1. 构建 RAG 上下文 ----
    rag = build_context(user_id=user_id, query=query)

    # RAG 指标
    try:
        from app.monitoring.metrics import track_rag
        knowledge_chunks_for_metric = [c for c in rag["knowledge_context"] if c["score"] > 0.5]
        track_rag(has_results=len(knowledge_chunks_for_metric) > 0)
    except Exception:
        pass

    # 用户长期信息
    if rag["memory_context"]:
        memory_block = "\n".join(f"- {t}" for t in rag["memory_context"])
    else:
        memory_block = "（暂无）"

    # 知识库参考（score > 0.5）
    knowledge_chunks = [c for c in rag["knowledge_context"] if c["score"] > 0.5]
    if knowledge_chunks:
        knowledge_block = "\n".join(
            f"- [{c['score']:.2f}] {c['content']}" for c in knowledge_chunks
        )
    else:
        knowledge_block = "（暂无相关参考）"

    # ---- 2. 构造融合 system prompt ----
    agent_tool_prompt = get_active_prompt("agent_tool") or DEFAULT_PROMPTS["agent_tool"]
    system_prompt = f"""{agent_tool_prompt}

## 回答规则（严格遵守）

### 知识库优先
- **必须优先参考**下方的「知识库参考」来提供专业知识，确保回答有据可依
- 回答中引用的概念、数据、方法必须来源于知识库，不得凭空编造
- 如果问题涉及基金风险、基金信息、收益计算，使用对应工具

### 无法回答时
- 如果知识库和工具都无法回答，请明确告知用户："抱歉，知识库中暂无相关信息，建议咨询专业投资顾问"
- **严禁编造任何金融数据、概念或建议**

### 回答格式
- 用中文回复，分点说明，简洁准确
- 获取工具结果后，用自然语言向用户解释
- 区分知识解释和投资建议：知识库内容仅用于解释概念和分析方法，不构成投资建议
- 如涉及投资建议，必须在末尾添加风险提示

### 禁止行为
- **禁止编造金融数据**：所有数据必须来自工具结果或知识库参考
- **禁止猜测**：不确定时明确说明，不要猜测
- **禁止以知识库内容充当投资建议**：知识库只提供知识参考，不提供投资决策
"""

    user_content = (
        f"## 用户长期信息\n{memory_block}\n\n"
        f"## 知识库参考\n{knowledge_block}\n\n"
        f"## 用户问题\n{query}"
    )

    result = _agent_loop_core(
        system_prompt=system_prompt,
        user_content=user_content,
        user_id=user_id,
        history_messages=history_messages,
        user_level=user_level,
    )
    result["knowledge_chunks"] = len(knowledge_chunks)
    result["knowledge_scores"] = [round(c["score"], 2) for c in knowledge_chunks]
    result["rag_sources"] = [
        {
            "document_name": c.get("document_name", ""),
            "content": c["content"][:300],
            "score": round(c["score"], 4),
            "category": c.get("metadata", {}).get("category", ""),
        }
        for c in knowledge_chunks
    ]
    return result


def agent_plan_loop(
    user_id: int, query: str, history_messages: list[dict] | None = None
) -> dict:
    """Agent Planning 循环：规划 → 逐步执行工具 → 综合回答。

    流程：
        1. planner_service.plan_task(query) → 生成任务计划
        2. 如果无计划（简单对话），直接使用 agent_loop_with_rag
        3. 按计划逐步执行工具，收集结果
        4. 将所有结果发送给 DeepSeek，综合作答

    Args:
        user_id:          用户 ID
        query:            用户问题
        history_messages: 历史对话消息列表

    Returns:
        {
            answer: str,
            plan: [...],          # 任务计划
            step_results: [...],   # 每步执行结果
            usage: dict,           # token 用量
            mode: "planning" | "direct"
        }
    """
    from app.services.planner_service import plan_task

    logger.info("[agent] plan_loop start: user_id=%d query=%s", user_id, query[:60])

    # ---- 1. 规划 ----
    plan = plan_task(query)

    if not plan:
        # 简单任务或无工具需求 → 回退到 RAG 模式
        logger.info("[agent] plan_loop empty plan → fallback to RAG mode")
        result = agent_loop_with_rag(user_id, query, history_messages)
        result["plan"] = []
        result["step_results"] = []
        result["mode"] = "direct"
        return result

    logger.info("[agent] plan_loop plan: %d step(s)", len(plan))
    for s in plan:
        logger.info("[agent]   step %d: %s(%s)", s["step"], s["action"], s["args"])

    # ---- 2. 逐步执行 ----
    step_results = []
    for step in plan:
        action = step["action"]
        args = step.get("args", {})
        step_num = step["step"]

        logger.info("[agent] plan_loop step %d/%d: %s", step_num, len(plan), action)

        try:
            result = tool_manager.execute(action, **args)
        except Exception as e:
            result = {"error": str(e)}

        step_results.append({
            "step": step_num,
            "action": action,
            "args": args,
            "result": result,
        })

    # ---- 3. 构建 RAG 上下文 + 综合回答 ----
    rag = build_context(user_id=user_id, query=query)

    if rag["memory_context"]:
        memory_block = "\n".join(f"- {t}" for t in rag["memory_context"])
    else:
        memory_block = "（暂无）"

    knowledge_chunks = [c for c in rag["knowledge_context"] if c["score"] > 0.5]
    if knowledge_chunks:
        knowledge_block = "\n".join(
            f"- [{c['score']:.2f}] {c['content']}" for c in knowledge_chunks
        )
    else:
        knowledge_block = "（暂无相关参考）"

    # 构建工具执行结果摘要
    tool_results_text_parts = []
    for sr in step_results:
        import json
        result_preview = json.dumps(sr["result"], ensure_ascii=False)
        if len(result_preview) > 400:
            result_preview = result_preview[:400] + "..."
        tool_results_text_parts.append(
            f"### 步骤 {sr['step']}: {sr['action']}\n"
            f"参数: {json.dumps(sr['args'], ensure_ascii=False)}\n"
            f"结果: {result_preview}"
        )
    tool_results_text = "\n\n".join(tool_results_text_parts)

    synthesis_base = get_active_prompt("agent_synthesis") or DEFAULT_PROMPTS["agent_synthesis"]
    synthesis_system = f"""{synthesis_base}

回答规则：
- **知识库优先**：优先参考「知识库参考」中的专业知识来回答问题，确保回答有据可依
- 综合所有步骤的执行结果，不要遗漏任何关键数据
- 用自然语言组织回答，分点说明，让用户容易理解
- 如果某步骤失败，如实说明，不要编造数据

重要约束：
- **禁止编造金融数据**：所有数据必须来自工具执行结果或知识库参考
- **不确定时明确说明**：如果知识库和工具结果都无法回答，请告知用户
- **区分知识解释和投资建议**：知识库内容仅用于解释概念和分析方法，不构成投资建议
- **投资建议必须加风险提示**：如果涉及投资建议，必须在末尾添加风险提示
"""

    synthesis_user = f"""## 用户长期信息
{memory_block}

## 知识库参考
{knowledge_block}

## 原始问题
{query}

## 任务计划和执行结果
{tool_results_text}

请综合以上信息，给出完整的回答。"""

    # 构建消息列表
    messages = [
        {"role": "system", "content": synthesis_system},
    ]
    if history_messages:
        messages.append({
            "role": "system",
            "content": "以下是你们之前的历史对话，请参考历史上下文来理解用户当前的问题：",
        })
        messages.extend(history_messages)
    messages.append({"role": "user", "content": synthesis_user})

    # 调用 DeepSeek 综合回答（此时不带 tools，直接回答）
    synth_resp = _call_deepseek(messages, with_tools=False)
    final_answer = synth_resp["choices"][0]["message"].get("content", "")
    synth_usage = synth_resp.get("usage", {})

    logger.info("[agent] plan_loop end: steps=%d answer_len=%d",
                len(step_results), len(final_answer))

    # 指标: planning 模式
    try:
        from app.monitoring.metrics import track_agent, track_token
        track_agent(mode="planning", status="success")
        track_token(model=settings.DEEPSEEK_MODEL, usage=synth_usage)
    except Exception:
        pass

    return {
        "answer": final_answer,
        "plan": plan,
        "step_results": step_results,
        "usage": synth_usage,
        "mode": "planning",
    }


def agent_reflection_loop(
    user_id: int, query: str, history_messages: list[dict] | None = None
) -> dict:
    """Agent Reflection 循环：规划 → 执行 → 反思 → 修正。

    流程：
        1. planner_service.plan_task(query) → 生成任务计划
        2. 如果无计划（简单对话），直接使用 agent_loop_with_rag（不触发反思）
        3. 按计划逐步执行工具，收集结果
        4. 构建 RAG 上下文 + 生成初始回答
        5. reflection_service.reflect_answer() 评估质量
        6. 如果 approved=False → 带上修改建议重新生成回答（最多 1 轮）

    Args:
        user_id:          用户 ID
        query:            用户问题
        history_messages: 历史对话消息列表

    Returns:
        {
            answer: str,
            reflection: {score, approved, reason, suggestions},
            plan: [...],
            step_results: [...],
            usage: dict,
            mode: "reflection" | "direct"
        }
    """
    from app.services.planner_service import plan_task
    from app.services.reflection_service import reflect_answer, should_reflect
    from app.services.trace_service import create_trace, add_trace_step, finish_trace
    from app.services.evaluation_service import evaluate_agent_trace
    from app.services.optimization_service import get_active_optimization_config

    logger.info("[agent] reflection_loop start: user_id=%d query=%s",
                user_id, query[:60])

    # ---- 0. Security Check (Input) ----
    try:
        from app.security.prompt_guard import PromptGuard
        sec_input = PromptGuard.check_input(query, user_id=user_id)
        if sec_input["blocked"]:
            logger.warning("[agent] reflection_loop BLOCKED by input security: %s",
                           sec_input["block_reason"])
            return {
                "answer": "抱歉，您的请求因安全原因被拦截。" + sec_input["block_reason"],
                "reflection": None,
                "plan": [],
                "step_results": [],
                "usage": {},
                "mode": "blocked",
                "trace_id": None,
                "security": {"blocked": True, "reason": sec_input["block_reason"]},
            }
    except Exception as e:
        logger.warning("[agent] security input check failed (degraded): %s", e)

    # ---- 0. 创建 Trace ----
    t_start = time.time()
    trace_id = create_trace(user_id=user_id, query=query, mode="reflection")

    # ---- 1. 规划 ----
    plan = plan_task(query)
    add_trace_step(trace_id, "planner", output_data={"steps": len(plan), "plan": plan})

    if not plan:
        # 简单对话 → 不触发反思，直接用 RAG 模式
        logger.info("[agent] reflection_loop empty plan → fallback to RAG mode")
        result = agent_loop_with_rag(user_id, query, history_messages)
        result["reflection"] = None
        result["plan"] = []
        result["step_results"] = []
        result["mode"] = "direct"
        result["trace_id"] = trace_id
        finish_trace(trace_id, total_tokens=result.get("usage", {}).get("total_tokens", 0),
                     status="success")
        # 指标: direct 模式
        try:
            from app.monitoring.metrics import track_agent, track_token
            track_agent(mode="direct", status="success")
            track_token(model=settings.DEEPSEEK_MODEL, usage=result.get("usage", {}))
        except Exception:
            pass
        return result

    logger.info("[agent] reflection_loop plan: %d step(s)", len(plan))

    # ---- 2. 逐步执行工具 ----
    step_results = []
    for step in plan:
        action = step["action"]
        args = step.get("args", {})
        step_num = step["step"]

        logger.info("[agent] reflection_loop step %d/%d: %s",
                    step_num, len(plan), action)

        t_tool_start = time.time()
        try:
            result = tool_manager.execute(action, **args)
        except Exception as e:
            result = {"error": str(e)}
        t_tool_ms = int((time.time() - t_tool_start) * 1000)

        step_results.append({
            "step": step_num,
            "action": action,
            "args": args,
            "result": result,
        })

        # Trace: 每个工具调用
        add_trace_step(trace_id, "tool", step_name=action,
                       input_data=args,
                       output_data={"result_keys": list(result.keys()) if isinstance(result, dict) else []},
                       duration_ms=t_tool_ms)

    # ---- 3. 构建 RAG 上下文 ----
    t_rag_start = time.time()
    rag = build_context(user_id=user_id, query=query)
    t_rag_ms = int((time.time() - t_rag_start) * 1000)

    # Trace: memory
    add_trace_step(trace_id, "memory",
                   output_data={"count": len(rag["memory_context"])},
                   duration_ms=t_rag_ms)

    if rag["memory_context"]:
        memory_block = "\n".join(f"- {t}" for t in rag["memory_context"])
    else:
        memory_block = "（暂无）"

    knowledge_chunks = [c for c in rag["knowledge_context"] if c["score"] > 0.5]
    # Trace: rag
    add_trace_step(trace_id, "rag",
                   output_data={"chunks": len(knowledge_chunks),
                                "scores": [round(c["score"], 2) for c in knowledge_chunks[:5]]})

    if knowledge_chunks:
        knowledge_block = "\n".join(
            f"- [{c['score']:.2f}] {c['content']}" for c in knowledge_chunks
        )
    else:
        knowledge_block = "（暂无相关参考）"

    tool_results_text_parts = []
    for sr in step_results:
        import json
        result_preview = json.dumps(sr["result"], ensure_ascii=False)
        if len(result_preview) > 400:
            result_preview = result_preview[:400] + "..."
        tool_results_text_parts.append(
            f"### 步骤 {sr['step']}: {sr['action']}\n"
            f"参数: {json.dumps(sr['args'], ensure_ascii=False)}\n"
            f"结果: {result_preview}"
        )
    tool_results_text = "\n\n".join(tool_results_text_parts)
    context_summary = f"用户信息: {memory_block}\n知识库: {knowledge_block}"

    # ---- 4. 生成初始回答 ----
    # 读取优化配置，动态增强 system prompt
    opt_config = get_active_optimization_config()

    synthesis_base = get_active_prompt("agent_synthesis") or DEFAULT_PROMPTS["agent_synthesis"]
    synthesis_system = synthesis_base

    # 动态追加优化规则
    if opt_config.required_sections:
        sections_rule = "- 回答中必须包含以下段落：" + "、".join(opt_config.required_sections)
        synthesis_system += sections_rule + "\n"
    if opt_config.prompt_appendix:
        synthesis_system += "\n" + opt_config.prompt_appendix + "\n"

    synthesis_system += """
回答规则：
- **知识库优先**：优先参考「知识库参考」中的专业知识来回答问题，确保回答有据可依
- 综合所有步骤的执行结果，不要遗漏任何关键数据

重要约束：
- **禁止编造金融数据**：所有数据必须来自工具执行结果或知识库参考
- **不确定时明确说明**：如果知识库和工具结果都无法回答，请明确告知用户
- **区分知识解释和投资建议**：知识库内容仅用于解释概念和分析方法，不构成投资建议
- **投资建议必须加风险提示**：如果涉及投资建议，请在末尾添加风险提示
"""

    synthesis_user = f"""## 用户长期信息
{memory_block}

## 知识库参考
{knowledge_block}

## 原始问题
{query}

## 任务计划和执行结果
{tool_results_text}

请综合以上信息，给出完整的回答。"""

    messages = [
        {"role": "system", "content": synthesis_system},
    ]
    if history_messages:
        messages.append({
            "role": "system",
            "content": "以下是你们之前的历史对话，请参考历史上下文来理解用户当前的问题：",
        })
        messages.extend(history_messages)
    messages.append({"role": "user", "content": synthesis_user})

    t_gen_start = time.time()
    synth_resp = _call_deepseek(messages, with_tools=False)
    initial_answer = synth_resp["choices"][0]["message"].get("content", "")
    synth_usage = synth_resp.get("usage", {})
    total_usage = dict(synth_usage)
    t_gen_ms = int((time.time() - t_gen_start) * 1000)

    # Trace: generation
    add_trace_step(trace_id, "generation",
                   output_data={"answer_len": len(initial_answer)},
                   duration_ms=t_gen_ms)

    logger.info("[agent] reflection_loop initial answer: len=%d", len(initial_answer))

    # ---- 5. 反思评估 ----
    reflection = None
    final_answer = initial_answer

    if should_reflect(query, initial_answer, has_tool_calls=bool(step_results)):
        t_ref_start = time.time()
        reflection = reflect_answer(
            query=query,
            answer=initial_answer,
            tool_results=step_results,
            context=context_summary,
        )
        t_ref_ms = int((time.time() - t_ref_start) * 1000)
        ref_usage = reflection.get("usage", {})
        for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
            total_usage[k] = total_usage.get(k, 0) + ref_usage.get(k, 0)

        # Trace: reflection
        add_trace_step(trace_id, "reflection",
                       output_data={
                           "score": reflection["score"],
                           "approved": reflection["approved"],
                           "reason": reflection["reason"][:200],
                       },
                       duration_ms=t_ref_ms)

        # Reflection 指标
        try:
            from app.monitoring.metrics import track_reflection
            track_reflection(approved=reflection["approved"])
        except Exception:
            pass

        logger.info("[agent] reflection: score=%d approved=%s",
                    reflection["score"], reflection["approved"])

        # ---- 6. 如果不通过，重新生成 ----
        if not reflection["approved"]:
            logger.info("[agent] reflection NOT approved → regenerating answer")

            correction_base = get_active_prompt("agent_correction") or DEFAULT_PROMPTS["agent_correction"]
            correction_system = correction_base

            correction_user = f"""## 用户问题
{query}

## 你之前的回答
{initial_answer}

## 审核反馈
- 评分: {reflection['score']}/10
- 原因: {reflection['reason']}
- 建议: {reflection['suggestions']}

## 可参考的工具数据
{tool_results_text}

## 用户上下文
{context_summary}

请根据审核反馈重新生成一个修正后的回答。"""

            correction_messages = [
                {"role": "system", "content": correction_system},
                {"role": "user", "content": correction_user},
            ]

            correction_resp = _call_deepseek(correction_messages, with_tools=False)
            final_answer = correction_resp["choices"][0]["message"].get("content", "")
            corr_usage = correction_resp.get("usage", {})
            for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
                total_usage[k] = total_usage.get(k, 0) + corr_usage.get(k, 0)

            # Trace: correction generation
            add_trace_step(trace_id, "generation",
                           step_name="correction",
                           output_data={"answer_len": len(final_answer)})

            logger.info("[agent] reflection_loop corrected answer: len=%d",
                        len(final_answer))
    else:
        logger.info("[agent] reflection_loop: skip reflection (simple/no tools)")

    # 清理 reflection 中的 usage（不暴露给外层）
    if reflection:
        reflection.pop("usage", None)

    logger.info("[agent] reflection_loop end: steps=%d answer_len=%d tokens=%d",
                len(step_results), len(final_answer),
                total_usage.get("total_tokens", 0))

    # ---- 完成 Trace ----
    finish_trace(trace_id, total_tokens=total_usage.get("total_tokens", 0), status="success")

    # ---- 监控指标 ----
    try:
        from app.monitoring.metrics import track_agent, track_token
        track_agent(mode="reflection", status="success")
        track_token(model=settings.DEEPSEEK_MODEL, usage=total_usage)
    except Exception:
        pass

    # ---- 自动评测（同步，失败不影响返回）----
    try:
        evaluate_agent_trace(trace_id, user_id)
    except Exception as e:
        logger.warning("[agent] auto-evaluation failed (degraded): %s", e)

    # ---- Security Check (Output) ----
    sec_output = None
    try:
        from app.security.prompt_guard import PromptGuard
        sec_output = PromptGuard.check_output(final_answer, query=query, user_id=user_id)
        if sec_output["blocked"]:
            logger.warning("[agent] reflection_loop BLOCKED by output security: %s",
                           sec_output["block_reason"])
            return {
                "answer": "抱歉，回答因安全原因被拦截。",
                "reflection": reflection,
                "plan": plan,
                "step_results": step_results,
                "usage": total_usage,
                "mode": "blocked",
                "trace_id": trace_id,
                "security": {"blocked": True, "reason": sec_output["block_reason"]},
            }
        final_answer = sec_output.get("sanitized_answer", final_answer)
    except Exception as e:
        logger.warning("[agent] security output check failed (degraded): %s", e)

    return {
        "answer": final_answer,
        "reflection": reflection,
        "plan": plan,
        "step_results": step_results,
        "usage": total_usage,
        "mode": "reflection",
        "trace_id": trace_id,  # 透传给调用方
    }
