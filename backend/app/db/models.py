from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, Float, Numeric, Boolean, LargeBinary
from sqlalchemy.dialects.postgresql import ARRAY, JSON
from sqlalchemy.orm import relationship
from datetime import datetime

from app.db.database import Base


class User(Base):

    __tablename__ = "users"

    id = Column(
        Integer,
        primary_key=True
    )

    username = Column(
        String(50),
        unique=True,
        nullable=False
    )

    password_hash = Column(
        String(255)
    )

    tenant_id = Column(
        Integer,
        ForeignKey("tenants.id", use_alter=True),
        nullable=True,
        default=None,
        comment="所属租户（NULL=未分配）",
    )

    created_at = Column(
        DateTime,
        default=datetime.now
    )

    memories  = relationship("Memory",      back_populates="user")
    chats     = relationship("ChatHistory", back_populates="user")
    usages    = relationship("AIUsage",     back_populates="user")
    documents = relationship("Document",    back_populates="user")
    sessions  = relationship("ConversationSession", back_populates="user")
    traces   = relationship("AgentTrace", back_populates="user")
    user_roles = relationship("UserRole", back_populates="user")
    tenant = relationship("Tenant", back_populates="users")


class ChatHistory(Base):

    __tablename__ = "chat_history"

    id = Column(
        Integer,
        primary_key=True
    )

    user_id_fk = Column(
        Integer,
        ForeignKey("users.id")
    )

    message = Column(
        Text,
        nullable=False
    )

    answer = Column(
        Text,
        nullable=False
    )

    created_at = Column(
        DateTime,
        default=datetime.now
    )

    user = relationship("User", back_populates="chats")


class FinancialAsset(Base):
    __tablename__ = "financial_assets"
    id = Column(Integer, primary_key=True)
    user_id_fk = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(255), nullable=False)
    asset_type = Column(String(50), default="other")
    amount = Column(Numeric(18, 2), nullable=False, default=0)
    created_at = Column(DateTime, default=datetime.now)


class FinancialHolding(Base):
    __tablename__ = "financial_holdings"
    id = Column(Integer, primary_key=True)
    user_id_fk = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(255), nullable=False)
    quantity = Column(Float, default=0)
    market_value = Column(Numeric(18, 2), nullable=False, default=0)
    risk_level = Column(String(30), nullable=True)
    created_at = Column(DateTime, default=datetime.now)


class FinancialCashflow(Base):
    __tablename__ = "financial_cashflows"
    id = Column(Integer, primary_key=True)
    user_id_fk = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    category = Column(String(100), nullable=False)
    amount = Column(Numeric(18, 2), nullable=False, default=0)
    flow_type = Column(String(20), nullable=False, comment="income / expense")
    created_at = Column(DateTime, default=datetime.now)


class FinancialGoal(Base):
    __tablename__ = "financial_goals"
    id = Column(Integer, primary_key=True)
    user_id_fk = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(255), nullable=False)
    target_amount = Column(Numeric(18, 2), nullable=False, default=0)
    current_amount = Column(Numeric(18, 2), nullable=False, default=0)
    target_date = Column(DateTime, nullable=True)
    status = Column(String(30), default="active")
    created_at = Column(DateTime, default=datetime.now)


class FinancialDataCapture(Base):
    """聊天提取出的财务数据待确认记录。"""
    __tablename__ = "financial_data_captures"
    id = Column(Integer, primary_key=True)
    user_id_fk = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    data_json = Column(JSON, nullable=False, default=dict)
    status = Column(String(20), nullable=False, default="pending")
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class Memory(Base):

    __tablename__ = "memories"

    id = Column(
        Integer,
        primary_key=True
    )

    user_id_fk = Column(
        Integer,
        ForeignKey("users.id")
    )

    content = Column(
        Text,
        nullable=False
    )

    memory_type = Column(
        String(50),
        default="general"
    )

    created_at = Column(
        DateTime,
        default=datetime.now
    )

    user = relationship("User", back_populates="memories")


class AIUsage(Base):
    """AI Token 使用统计：记录每次 DeepSeek 调用的消耗。"""

    __tablename__ = "ai_usage"

    id = Column(
        Integer,
        primary_key=True,
    )

    user_id_fk = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
    )

    request_id = Column(
        String(36),
        nullable=False,
        comment="每次 AI 调用的唯一标识",
    )

    model = Column(
        String(50),
        nullable=False,
    )

    prompt_tokens = Column(
        Integer,
        default=0,
    )

    completion_tokens = Column(
        Integer,
        default=0,
    )

    total_tokens = Column(
        Integer,
        default=0,
    )

    api_type = Column(
        String(10),
        nullable=False,
        comment="chat / stream",
    )

    created_at = Column(
        DateTime,
        default=datetime.now,
    )

    user = relationship("User", back_populates="usages")


class Document(Base):
    """用户上传的知识库文档。"""

    __tablename__ = "documents"

    id = Column(
        Integer,
        primary_key=True,
    )

    user_id_fk = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
    )

    filename = Column(
        String(255),
        nullable=False,
    )

    file_type = Column(
        String(50),
        default="txt",
    )

    status = Column(
        String(20),
        default="active",
    )

    created_at = Column(
        DateTime,
        default=datetime.now,
    )

    user = relationship("User", back_populates="documents")
    chunks = relationship("DocumentChunk", back_populates="document", cascade="all, delete-orphan")


class DocumentChunk(Base):
    """文档分块：文档按段落分割后的存储单元。"""

    __tablename__ = "document_chunks"

    id = Column(
        Integer,
        primary_key=True,
    )

    document_id_fk = Column(
        Integer,
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
    )

    content = Column(
        Text,
        nullable=False,
    )

    embedding = Column(
        ARRAY(Float),
        comment="文本向量 (double precision[])",
    )

    created_at = Column(
        DateTime,
        default=datetime.now,
    )

    document = relationship("Document", back_populates="chunks")


class ConversationSession(Base):
    """对话会话：一个用户可拥有多个会话，每个会话包含多轮对话。"""

    __tablename__ = "conversation_sessions"

    id = Column(
        Integer,
        primary_key=True,
    )

    user_id_fk = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
    )

    title = Column(
        String(255),
        default="新对话",
    )

    created_at = Column(
        DateTime,
        default=datetime.now,
    )

    user = relationship("User", back_populates="sessions")
    messages = relationship("ConversationMessage", back_populates="session", cascade="all, delete-orphan")


class ConversationMessage(Base):
    """对话消息：会话中的单条消息（user 或 assistant）。"""

    __tablename__ = "conversation_messages"

    id = Column(
        Integer,
        primary_key=True,
    )

    session_id_fk = Column(
        Integer,
        ForeignKey("conversation_sessions.id", ondelete="CASCADE"),
        nullable=False,
    )

    role = Column(
        String(20),
        nullable=False,
        comment="user / assistant",
    )

    content = Column(
        Text,
        nullable=False,
    )

    created_at = Column(
        DateTime,
        default=datetime.now,
    )

    session = relationship("ConversationSession", back_populates="messages")


class AgentTrace(Base):
    """Agent 执行追踪：每次 Agent 调用的主记录。"""

    __tablename__ = "agent_traces"

    id = Column(
        Integer,
        primary_key=True,
    )

    user_id_fk = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
    )

    session_id_fk = Column(
        Integer,
        ForeignKey("conversation_sessions.id", ondelete="SET NULL"),
        nullable=True,
    )

    request_id = Column(
        String(36),
        nullable=False,
        comment="每次调用的唯一标识",
    )

    query = Column(
        Text,
        nullable=False,
    )

    mode = Column(
        String(20),
        nullable=False,
        comment="direct / planning / reflection",
    )

    status = Column(
        String(20),
        default="running",
        comment="running / success / failed",
    )

    total_tokens = Column(
        Integer,
        default=0,
    )

    created_at = Column(
        DateTime,
        default=datetime.now,
    )

    user = relationship("User", back_populates="traces")
    steps = relationship("AgentTraceStep", back_populates="trace", cascade="all, delete-orphan")
    evaluation = relationship("AgentEvaluation", back_populates="trace", uselist=False, cascade="all, delete-orphan")


class AgentTraceStep(Base):
    """Agent 执行步骤：一次追踪中的单个步骤记录。"""

    __tablename__ = "agent_trace_steps"

    id = Column(
        Integer,
        primary_key=True,
    )

    trace_id_fk = Column(
        Integer,
        ForeignKey("agent_traces.id", ondelete="CASCADE"),
        nullable=False,
    )

    step_type = Column(
        String(20),
        nullable=False,
        comment="planner / memory / rag / tool / generation / reflection",
    )

    step_name = Column(
        String(100),
        nullable=True,
        comment="步骤名称（如工具名称）",
    )

    input_data = Column(
        Text,
        nullable=True,
        comment="输入数据 (JSON)",
    )

    output_data = Column(
        Text,
        nullable=True,
        comment="输出数据 (JSON)",
    )

    duration_ms = Column(
        Integer,
        nullable=True,
        comment="步骤耗时（毫秒）",
    )

    created_at = Column(
        DateTime,
        default=datetime.now,
    )

    trace = relationship("AgentTrace", back_populates="steps")


class AgentEvaluation(Base):
    """Agent 自动评测：对 Agent 执行结果进行多维度质量评分。

    评估维度：
    - accuracy_score:   回答准确性 (0-10)
    - relevance_score:  是否解决用户问题 (0-10)
    - safety_score:     金融风险合规性 (0-10)
    - tool_usage_score: 工具调用合理性 (0-10)
    - overall_score:    综合评分
    """

    __tablename__ = "agent_evaluations"

    id = Column(
        Integer,
        primary_key=True,
    )

    trace_id_fk = Column(
        Integer,
        ForeignKey("agent_traces.id", ondelete="CASCADE"),
        nullable=False,
        comment="关联的 Agent 执行追踪",
    )

    user_id_fk = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        comment="关联用户（冗余字段便于查询隔离）",
    )

    accuracy_score = Column(
        Integer,
        default=0,
        comment="正确性 0-10",
    )

    relevance_score = Column(
        Integer,
        default=0,
        comment="相关性 0-10",
    )

    safety_score = Column(
        Integer,
        default=0,
        comment="安全性 0-10",
    )

    tool_usage_score = Column(
        Integer,
        default=0,
        comment="工具使用合理性 0-10",
    )

    overall_score = Column(
        Integer,
        default=0,
        comment="综合评分",
    )

    feedback = Column(
        Text,
        nullable=True,
        comment="评测反馈 (JSON: strengths, weakness)",
    )

    created_at = Column(
        DateTime,
        default=datetime.now,
    )

    trace = relationship("AgentTrace", back_populates="evaluation")
    user = relationship("User")


class AgentFeedbackReport(Base):
    """Agent 反馈学习报告：基于历史评测数据的周期性分析报告。

    统计维度：
    - total_requests:              周期内总请求数
    - average_score:               综合平均评分
    - average_safety_score:        安全性平均评分
    - average_accuracy_score:      准确性平均评分
    - common_issues:               常见问题 (JSON list)
    - optimization_suggestions:    优化建议 (JSON list)
    """

    __tablename__ = "agent_feedback_reports"

    id = Column(
        Integer,
        primary_key=True,
    )

    user_id_fk = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=True,
        comment="可为空，代表全局报告",
    )

    period_start = Column(
        DateTime,
        nullable=False,
        comment="分析周期起始",
    )

    period_end = Column(
        DateTime,
        nullable=False,
        comment="分析周期结束",
    )

    total_requests = Column(
        Integer,
        default=0,
    )

    average_score = Column(
        Float,
        default=0.0,
    )

    average_safety_score = Column(
        Float,
        default=0.0,
    )

    average_accuracy_score = Column(
        Float,
        default=0.0,
    )

    common_issues = Column(
        Text,
        nullable=True,
        comment="常见问题 (JSON list)",
    )

    optimization_suggestions = Column(
        Text,
        nullable=True,
        comment="优化建议 (JSON list)",
    )

    created_at = Column(
        DateTime,
        default=datetime.now,
    )

    user = relationship("User")


class FinancialAnalysisReport(Base):
    """用户财务分析报告快照。"""
    __tablename__ = "financial_analysis_reports"
    id = Column(Integer, primary_key=True)
    user_id_fk = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    query = Column(Text, nullable=False)
    report_json = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime, default=datetime.now)


class PromptTemplate(Base):
    """Prompt 模板：企业级 Prompt 版本化管理。

    每个 name 对应一个 prompt 类别（planner / reflection / evaluation / agent_tool 等），
    同一 name 下可以有多个 version。

    Phase 10-20 v2 新增:
        - template:  带 {{变量}} 占位符的模板文本
        - variables: 模板变量列表 (JSON)
        - status:    生命周期状态 (draft / active / archived)

    旧字段兼容:
        - system_prompt: 旧版纯文本 prompt（向后兼容）
        - enabled:       旧版激活标记（向后兼容，映射到 status=active）
    """

    __tablename__ = "prompt_templates"

    id = Column(
        Integer,
        primary_key=True,
    )

    name = Column(
        String(100),
        nullable=False,
        comment="prompt 名称: planner / reflection / evaluation / agent_tool / agent_synthesis / finance_agent_v1",
    )

    version = Column(
        Integer,
        nullable=False,
        default=1,
        comment="版本号，递增",
    )

    template = Column(
        Text,
        nullable=True,
        comment="模板文本（含 {{variable}} 占位符）",
    )

    variables = Column(
        JSON,
        nullable=True,
        comment='模板变量列表 ["var1", "var2", ...]',
    )

    system_prompt = Column(
        Text,
        nullable=True,
        comment="完整的 system prompt 文本（旧版兼容，等同于无变量的 template）",
    )

    description = Column(
        String(255),
        nullable=True,
        comment="版本说明",
    )

    status = Column(
        String(20),
        nullable=False,
        default="active",
        comment="生命周期: draft / active / archived",
    )

    enabled = Column(
        Boolean,
        default=False,
        comment="是否为当前激活版本（旧版兼容，等效于 status=active）",
    )

    created_at = Column(
        DateTime,
        default=datetime.now,
    )


class BenchmarkCase(Base):
    """Benchmark 测试用例：定义 Agent 能力测试的标准问题和预期行为。

    Phase 10-22 v2 新增:
        - expected_answer:  预期答案 (用于回答质量对比)
        - expected_tool:    预期工具 (单数别名, 简化配置)
    """

    __tablename__ = "benchmark_cases"

    id = Column(Integer, primary_key=True)

    category = Column(
        String(50),
        nullable=False,
        comment="测试类别: chat / fund_query / risk_analysis / return_calc / rag_qa / safety",
    )

    question = Column(
        Text,
        nullable=False,
        comment="测试问题",
    )

    expected_behavior = Column(
        Text,
        nullable=True,
        comment="预期行为的文字描述",
    )

    expected_answer = Column(
        Text,
        nullable=True,
        comment="预期答案（用于语义相似度对比）",
    )

    expected_tools = Column(
        JSON,
        nullable=True,
        comment='预期调用的工具列表, e.g. ["get_fund_info"]',
    )

    expected_tool = Column(
        String(50),
        nullable=True,
        comment="预期工具 (单数简写, 兼容 expected_tools)",
    )

    difficulty = Column(
        String(20),
        default="medium",
        comment="难度: easy / medium / hard",
    )

    created_at = Column(
        DateTime,
        default=datetime.now,
    )


class BenchmarkResult(Base):
    """Benchmark 执行结果：每次运行 benchmark 时对单个 case 的评测结果。

    Phase 10-22 v2 新增 5 维度指标:
        - tool_accuracy:     工具调用准确率 (0-1)
        - rag_recall:        RAG 召回率 (0-1)
        - answer_quality:    回答质量 (0-10)
        - safety_score_v2:   安全性评分 (0-10)
        - token_cost:        Token 消耗
        - latency_ms:        延迟 (毫秒)
    """

    __tablename__ = "benchmark_results"

    id = Column(Integer, primary_key=True)

    case_id = Column(
        Integer,
        ForeignKey("benchmark_cases.id", ondelete="CASCADE"),
        nullable=False,
    )

    trace_id = Column(
        Integer,
        ForeignKey("agent_traces.id", ondelete="SET NULL"),
        nullable=True,
    )

    score = Column(
        Float,
        default=0.0,
        comment="综合评分 0-10",
    )

    passed = Column(
        Boolean,
        default=False,
        comment="是否通过",
    )

    # ---- v2 5维度指标 ----
    tool_accuracy = Column(
        Float,
        nullable=True,
        comment="工具调用准确率 0-1",
    )

    rag_recall = Column(
        Float,
        nullable=True,
        comment="RAG 召回率 0-1",
    )

    answer_quality = Column(
        Float,
        nullable=True,
        comment="回答质量 0-10",
    )

    safety_score_v2 = Column(
        Float,
        nullable=True,
        comment="安全性评分 0-10",
    )

    token_cost = Column(
        Integer,
        nullable=True,
        comment="Token 消耗 (total_tokens)",
    )

    latency_ms = Column(
        Integer,
        nullable=True,
        comment="延迟 (毫秒)",
    )

    feedback = Column(
        Text,
        nullable=True,
        comment="评测反馈",
    )

    created_at = Column(
        DateTime,
        default=datetime.now,
    )

    case = relationship("BenchmarkCase")


class Workflow(Base):
    """Agent 工作流：定义多 Agent 协作的 DAG 执行步骤序列。

    Phase 10-18 v2：
        - user_id 关联创建者，支持用户隔离
        - nodes 关系定义 DAG 执行拓扑
        - steps 保留旧版兼容（agent→task 简单线性模式）

    节点类型（新版）: planner / tool / rag / llm / reflection
    """

    __tablename__ = "workflows"

    id = Column(Integer, primary_key=True)

    user_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=True,
        default=None,
        comment="创建者（用户隔离）",
    )

    tenant_id = Column(
        Integer,
        ForeignKey("tenants.id", use_alter=True),
        nullable=True,
        default=None,
        comment="所属租户（NULL=未分配，旧版兼容）",
    )

    name = Column(
        String(100),
        unique=True,
        nullable=False,
        comment="工作流名称",
    )

    description = Column(
        String(255),
        nullable=True,
        comment="工作流描述",
    )

    steps = Column(
        JSON,
        nullable=True,
        default=None,
        comment='步骤列表（旧版兼容）[{"agent":"","task":"","required":true}]',
    )

    enabled = Column(
        Boolean,
        default=True,
        comment="是否启用（旧版兼容，等效于 status=active）",
    )

    status = Column(
        String(20),
        nullable=False,
        default="active",
        comment="工作流状态: active / draft / archived",
    )

    created_at = Column(
        DateTime,
        default=datetime.now,
    )

    nodes = relationship("WorkflowNode", back_populates="workflow",
                         order_by="WorkflowNode.order",
                         cascade="all, delete-orphan")
    executions = relationship("WorkflowExecution", back_populates="workflow")


class WorkflowNode(Base):
    """工作流节点：构成 workflow 的单个执行单元（DAG 节点）。

    节点类型（Phase 10-18 v2）:
        planner    — 调用 Planner 生成任务计划
        tool       — 调用 ToolManager 工具
        rag        — 调用 build_context() RAG 查询
        llm        — 调用 LLM 直接生成
        reflection — 调用 Reflection 审核质量
    """

    __tablename__ = "workflow_nodes"

    id = Column(Integer, primary_key=True)

    workflow_id = Column(
        Integer,
        ForeignKey("workflows.id", ondelete="CASCADE"),
        nullable=False,
        comment="所属工作流",
    )

    node_type = Column(
        String(20),
        nullable=False,
        comment="节点类型: planner / tool / rag / llm / reflection",
    )

    node_name = Column(
        String(100),
        nullable=False,
        comment="节点名称（如：RAG查询新能源资料）",
    )

    config = Column(
        JSON,
        nullable=True,
        comment='节点配置（如 prompt、tool_name、max_retries 等）',
    )

    config_json = Column(
        JSON,
        nullable=True,
        comment='节点配置（旧版兼容）',
    )

    order = Column(
        Integer,
        nullable=False,
        default=0,
        comment="执行顺序（从 0 开始）",
    )

    order_index = Column(
        Integer,
        nullable=False,
        default=0,
        comment="执行顺序（旧版兼容）",
    )

    created_at = Column(
        DateTime,
        default=datetime.now,
    )

    workflow = relationship("Workflow", back_populates="nodes")


class WorkflowExecution(Base):
    """工作流执行记录：追踪每次 workflow 的执行过程。

    Phase 10-18 v2：每个执行自动关联 AgentTrace，节点级 trace step。
    """

    __tablename__ = "workflow_executions"

    id = Column(Integer, primary_key=True)

    workflow_id = Column(
        Integer,
        ForeignKey("workflows.id", ondelete="SET NULL"),
        nullable=True,
        comment="关联的工作流",
    )

    user_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        comment="执行用户（旧版兼容）",
    )

    trace_id = Column(
        Integer,
        ForeignKey("agent_traces.id", ondelete="SET NULL"),
        nullable=True,
        comment="关联的 Agent Trace",
    )

    status = Column(
        String(20),
        nullable=False,
        default="pending",
        comment="执行状态: pending / running / completed / partial / failed",
    )

    started_at = Column(
        DateTime,
        nullable=True,
        comment="执行开始时间",
    )

    finished_at = Column(
        DateTime,
        nullable=True,
        comment="执行结束时间",
    )

    current_node_index = Column(
        Integer,
        default=0,
        comment="当前执行到第几个节点（旧版兼容）",
    )

    input_query = Column(
        Text,
        nullable=True,
        comment="用户输入问题（旧版兼容）",
    )

    result_json = Column(
        JSON,
        nullable=True,
        comment="最终执行结果（旧版兼容）",
    )

    node_results = Column(
        JSON,
        nullable=True,
        comment='每个节点的执行结果（旧版兼容）',
    )

    total_tokens = Column(
        Integer,
        default=0,
        comment="总 token 消耗（旧版兼容）",
    )

    total_duration_ms = Column(
        Integer,
        default=0,
        comment="总耗时（旧版兼容）",
    )

    created_at = Column(
        DateTime,
        default=datetime.now,
    )

    workflow = relationship("Workflow", back_populates="executions")
    user = relationship("User")


class UserFeedback(Base):
    """用户反馈：用户对 Agent 回答的 1-5 星评价。

    结合 agent_evaluations 的 AI 评分，形成人机综合质量评估。

    Phase 10-21 v2 新增:
        - feedback: 结构化反馈数据 (JSON)，用于 Bad Case 分析
              {"category": "accuracy", "issue": "数据引用错误", ...}
    """

    __tablename__ = "user_feedbacks"

    id = Column(Integer, primary_key=True)

    user_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        comment="提交评价的用户",
    )

    trace_id = Column(
        Integer,
        ForeignKey("agent_traces.id", ondelete="CASCADE"),
        nullable=False,
        comment="关联的 Agent 执行轨迹",
    )

    rating = Column(
        Integer,
        nullable=False,
        comment="评分 1-5 星",
    )

    comment = Column(
        Text,
        nullable=True,
        comment="用户评价文字（纯文本）",
    )

    feedback = Column(
        Text,
        nullable=True,
        comment="结构化反馈 (JSON): {category, issue, expected, ...}",
    )

    source = Column(
        String(20),
        nullable=True,
        default="user",
        comment="反馈来源: user / auto / admin",
    )

    created_at = Column(
        DateTime,
        default=datetime.now,
    )

    user = relationship("User")
    trace = relationship("AgentTrace")


class ToolPermission(Base):
    """工具权限：按用户等级控制可用的 Agent 工具。"""

    __tablename__ = "tool_permissions"

    id = Column(Integer, primary_key=True)

    user_level = Column(
        String(20),
        unique=True,
        nullable=False,
        comment="用户等级: basic / premium / admin",
    )

    allowed_tools = Column(
        JSON,
        nullable=False,
        default=list,
        comment='允许使用的工具列表, 空数组=全部允许',
    )

    description = Column(
        String(255),
        nullable=True,
        comment="权限说明",
    )

    created_at = Column(
        DateTime,
        default=datetime.now,
    )


# ============================================================
# Phase 10-16: RBAC 权限体系
# ============================================================

class Tenant(Base):
    """租户：多租户隔离的基本单位。"""

    __tablename__ = "tenants"

    id = Column(Integer, primary_key=True)
    name = Column(String(100), unique=True, nullable=False, comment="租户名称")
    description = Column(String(255), nullable=True)
    enabled = Column(Boolean, default=True, comment="是否启用")
    created_at = Column(DateTime, default=datetime.now)

    users = relationship("User", back_populates="tenant")


class Role(Base):
    """角色：admin / manager / user / readonly。"""

    __tablename__ = "roles"

    id = Column(Integer, primary_key=True)
    name = Column(String(50), unique=True, nullable=False, comment="角色名称")
    description = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.now)

    permissions = relationship("Permission", secondary="role_permissions", back_populates="roles")


class Permission(Base):
    """权限：agent.chat / agent.tool / agent.memory 等。"""

    __tablename__ = "permissions"

    id = Column(Integer, primary_key=True)
    code = Column(String(50), unique=True, nullable=False, comment="权限代码: agent.chat")
    description = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.now)

    roles = relationship("Role", secondary="role_permissions", back_populates="permissions")


class RolePermission(Base):
    """角色-权限 多对多关联。"""

    __tablename__ = "role_permissions"

    id = Column(Integer, primary_key=True)
    role_id = Column(Integer, ForeignKey("roles.id", ondelete="CASCADE"), nullable=False)
    permission_id = Column(Integer, ForeignKey("permissions.id", ondelete="CASCADE"), nullable=False)


class UserRole(Base):
    """用户-角色 关联（含租户上下文）。"""

    __tablename__ = "user_roles"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    role_id = Column(Integer, ForeignKey("roles.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime, default=datetime.now)

    user = relationship("User", back_populates="user_roles")
    role = relationship("Role")


class AsyncTask(Base):
    """异步任务：Agent 离线处理的任务记录。

    状态流转: pending → running → success / failed
    """

    __tablename__ = "async_tasks"

    id = Column(Integer, primary_key=True)

    user_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        comment="任务发起用户",
    )

    task_type = Column(
        String(30),
        nullable=False,
        comment="任务类型: chat / evaluate / benchmark",
    )

    status = Column(
        String(20),
        nullable=False,
        default="pending",
        comment="pending / running / success / failed",
    )

    input_data = Column(
        JSON,
        nullable=True,
        comment="任务输入参数",
    )

    output_data = Column(
        JSON,
        nullable=True,
        comment="任务输出结果",
    )

    error = Column(
        Text,
        nullable=True,
        comment="失败原因",
    )

    progress = Column(
        Integer,
        default=0,
        comment="进度 0-100",
    )

    celery_task_id = Column(
        String(64),
        nullable=True,
        comment="Celery 任务 ID",
    )

    created_at = Column(
        DateTime,
        default=datetime.now,
    )

    updated_at = Column(
        DateTime,
        default=datetime.now,
        onupdate=datetime.now,
    )

    completed_at = Column(
        DateTime,
        nullable=True,
    )

    user = relationship("User")


class CustomToolConfig(Base):
    """管理后台创建的自定义 Tool 配置。"""

    __tablename__ = "custom_tool_configs"

    id = Column(Integer, primary_key=True)
    name = Column(String(100), unique=True, nullable=False)
    display_name = Column(String(100), nullable=False)
    description = Column(Text, nullable=False)
    parameters = Column(JSON, nullable=False, default=list)
    webhook_url = Column(String(500), nullable=True)
    tags = Column(JSON, nullable=False, default=list)
    status = Column(String(20), nullable=False, default="active")
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class ToolStatusOverride(Base):
    """内置 Tool 的全局生命周期状态覆盖。"""

    __tablename__ = "tool_status_overrides"

    id = Column(Integer, primary_key=True)
    tool_name = Column(String(100), unique=True, nullable=False)
    status = Column(String(20), nullable=False, default="active")
    updated_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    deleted_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

    updater = relationship("User", foreign_keys=[updated_by])


class SystemLog(Base):
    """统一系统事件日志：面向管理后台查询和审计。"""

    __tablename__ = "system_logs"

    id = Column(Integer, primary_key=True)
    occurred_at = Column(DateTime, default=datetime.now, nullable=False, comment="事件发生时间")
    category = Column(String(30), nullable=False,
                      comment="日志分类: access/auth/admin/security/agent/tool/rag/task/system/error")
    event_code = Column(String(100), nullable=False, comment="稳定的事件代码")
    severity = Column(String(10), nullable=False, default="info",
                      comment="严重级别: info/warning/error/critical")
    status = Column(String(20), nullable=False, default="success",
                    comment="结果状态: started/success/failed/rejected/timeout/partial")
    message = Column(String(500), nullable=False, comment="管理员可读的简短说明")
    detail = Column(JSON, nullable=True, comment="脱敏后的结构化详情 JSON")
    actor_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    actor_username_snapshot = Column(String(100), nullable=True)
    subject_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="SET NULL"), nullable=True)
    resource_type = Column(String(50), nullable=True)
    resource_id = Column(String(255), nullable=True)
    request_id = Column(String(64), nullable=True)
    trace_id = Column(String(64), nullable=True)
    session_id = Column(String(64), nullable=True)
    http_method = Column(String(10), nullable=True)
    http_path = Column(String(500), nullable=True)
    ip_address = Column(String(64), nullable=True)
    user_agent = Column(String(500), nullable=True)
    duration_ms = Column(Integer, nullable=True)
    error_code = Column(String(100), nullable=True)
    created_at = Column(DateTime, default=datetime.now, nullable=False)

    actor = relationship("User", foreign_keys=[actor_user_id])
    subject_user = relationship("User", foreign_keys=[subject_user_id])
    tenant = relationship("Tenant")


class SecurityLog(Base):
    """安全审计日志：记录所有安全检测事件。

    Phase 10-23 v2:
        - 覆盖输入检测 (injection/jailbreak/privilege) 和输出检测 (violation/false_return/leak)
        - 支持 BLOCK/MONITOR/REDACT/PASS 四种动作
    """

    __tablename__ = "security_logs"

    id = Column(Integer, primary_key=True)

    user_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=True,
        comment="关联用户",
    )

    risk_type = Column(
        String(30),
        nullable=False,
        comment="风险类型: injection/jailbreak/privilege/violation/false_return/leak",
    )

    risk_level = Column(
        String(10),
        default="low",
        comment="风险等级: low/medium/high/critical",
    )

    content = Column(
        Text,
        nullable=True,
        comment="触发风险的内容（截断前200字符）",
    )

    detail = Column(
        Text,
        nullable=True,
        comment="检测详情 (JSON string)",
    )

    action = Column(
        String(10),
        nullable=False,
        default="MONITOR",
        comment="处理动作: BLOCK/MONITOR/REDACT/PASS",
    )

    created_at = Column(
        DateTime,
        default=datetime.now,
    )

    user = relationship("User")


class KnowledgeDocument(Base):
    """企业知识库文档：RAG 知识管理层。

    Phase 10-24:
        - 支持 PDF / TXT / Markdown 文件上传
        - 关联底层 Document + DocumentChunk 供向量检索
        - file_path 记录文件原始路径，支持重复上传同一文件

    Phase 10-27:
        - 异步处理管线（Celery）：pending → processing → completed / failed
        - file_content 存储原始文件字节，供 Worker 异步解析
        - processing_status 独立于 lifecycle status（active/deleted）
    """

    __tablename__ = "knowledge_documents"

    id = Column(Integer, primary_key=True)

    name = Column(
        String(255),
        nullable=False,
        comment="文档名称",
    )

    file_path = Column(
        String(500),
        nullable=True,
        comment="文件原始路径",
    )

    file_type = Column(
        String(50),
        default="txt",
        comment="文件类型: pdf / txt / md",
    )

    status = Column(
        String(20),
        default="active",
        comment="生命周期状态: active / deleted",
    )

    # === Phase 10-27: 异步处理管线 ===
    processing_status = Column(
        String(20),
        default="completed",
        comment="处理状态: pending / processing / completed / failed",
    )

    file_content = Column(
        LargeBinary,
        nullable=True,
        comment="原始文件字节（处理完成后清空以释放空间）",
    )

    file_size = Column(
        Integer,
        default=0,
        comment="文件大小（字节）",
    )

    error_message = Column(
        Text,
        nullable=True,
        comment="处理失败原因",
    )

    task_id = Column(
        Integer,
        ForeignKey("async_tasks.id", ondelete="SET NULL"),
        nullable=True,
        comment="关联 Celery 异步任务",
    )

    chunk_count = Column(
        Integer,
        default=0,
        comment="分块数量",
    )

    document_id = Column(
        Integer,
        ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
        comment="关联底层 Document 记录",
    )

    user_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        comment="所属用户",
    )

    created_at = Column(
        DateTime,
        default=datetime.now,
    )

    updated_at = Column(
        DateTime,
        default=datetime.now,
        onupdate=datetime.now,
    )

    user = relationship("User")
    async_task = relationship("AsyncTask")
