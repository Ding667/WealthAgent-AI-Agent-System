# WealthAgent 面试问题 100 问

> 按模块分类, 覆盖 AI 应用开发面试中可能被问到的所有维度的技术问题。
> 建议: 将这些问题过一遍, 确保每个问题都能用 1-2 分钟流畅回答。

---

## 一、架构设计 (12 题)

1. **请画出 WealthAgent 的整体架构图, 并说明各层职责。**
   提示: 前端层(Vue3) → API层(FastAPI) → 引擎层(Agent/RAG/Security) → 数据层(PG/Redis/Celery)

2. **为什么选择 FastAPI 而不是 Flask / Django?**
   提示: 异步原生支持(SSE流式)、Pydantic 自动校验、自动 OpenAPI 文档、类型安全

3. **项目中前后端如何通信?**
   提示: Axios HTTP + SSE(Server-Sent Events)流式推送, Vite proxy 解决跨域

4. **这个项目的数据流是怎样的? 从用户发消息到收到回答的全过程?**
   提示: Security Input Check → Planner → Tool Execute → Reflection → Security Output → SSE Stream → Evaluation

5. **为什么 SQLAlchemy 而不是直接用 psycopg2?**
   提示: ORM 避免手写 SQL, 迁移管理, 类型安全, 与 Pydantic 配合好

6. **Celery 在这个项目里承担什么角色? 为什么需要它?**
   提示: Benchmark 异步执行(50+用例耗时大), 任务状态轮询, Redis 作为 Broker

7. **为什么用 Redis? 有没有考虑过 RabbitMQ?**
   提示: 轻量级(一行 docker-compose), 足够用; Celery Broker + 缓存(未来)双重用途

8. **项目的部署方案? 怎么做到一键部署?**
   提示: docker-compose.yml 定义 5 个服务: api/db/redis/celery/frontend(nginx)

9. **如果要把这个项目部署到生产环境, 会如何设计?**
   提示: Nginx 反代 + HTTPS + Gunicorn/Uvicorn workers + 独立 DB 实例 + 日志收集 + 监控告警

10. **微服务化改造的话, 你会怎么拆?**
    提示: Agent Engine / RAG Service / Evaluation Service / Knowledge Service / Admin API 各自独立

11. **这个项目里日志和监控是怎么做的?**
    提示: Python logging → 文件/控制台; AgentTrace + TraceStep → 数据库 → 管理后台可视化

12. **项目的错误处理机制是什么样的?**
    提示: 全局 Exception Handler → ApiResponse 统一格式; 工具调用 try/catch → 错误通过 answer 告知用户

---

## 二、RAG 检索增强生成 (14 题)

13. **什么是 RAG? 为什么需要它?**
    提示: 大模型知识截止日期限制 + 专业领域知识缺失; RAG = 检索 + 生成, 用外部文档补充上下文

14. **你的 RAG Pipeline 是怎么设计的? 每一步做了什么?**
    提示: Upload → Parse(PyPDF) → Split(语义分块500字) → Embed(BGE 512维) → Store(PGVector) → Search(cos)

15. **为什么分块大小选 500 字符?**
    提示: 金融文档段落通常 300-800 字, 500 能保持语义完整又不至于太长稀释检索精度

16. **为什么选择 BGE-small-zh-v1.5 这个 embedding 模型?**
    提示: 中文语义效果好, 轻量(512维), 开源免费, 适合中文金融场景

17. **为什么不用 OpenAI Embedding?**
    提示: 不依赖外部 API(延迟+成本), 数据不出域(金融合规), 本地部署可控

18. **向量数据库为什么选 PGVector 而不是 Milvus/Qdrant/Pinecone?**
    提示: 少运维负担, 事务一致性, 万级数据够用; 百万级可开 HNSW 索引

19. **RAG 的检索策略是什么? 关键词 + 向量混合检索?**
    提示: 当前纯语义检索(cos相似度)。融合方案: BM25 关键词召回 + 向量语义召回 → RRF 融合排序

20. **怎么评估 RAG 的检索效果?**
    提示: Hit Rate / MRR; Benchmark 里的 RAG 用例; 人工审核 Top-K 相关性

21. **RAG 的召回怎么调优?**
    提示: 调整 chunk_size/chunk_overlap; 优化 embedding 模型; 引入 reranker 二次排序

22. **遇到过 RAG 检索不准的情况吗? 怎么处理的?**
    提示: 如果用户问题与文档术语不匹配→扩充同义词; 长文档跨段答案→调整分块策略增加 overlap

23. **你的 RAG 支持多模态吗? 图片/表格怎么处理?**
    提示: 当前仅文本; 扩展方案: OCR 提取图片文字 + 表格解析为结构化数据

24. **KnowledgeDocument 和 Document 为什么设计成两张表?**
    提示: KnowledgeDocument → 管理层(name/file_path/status/chunk_count); Document → 向量检索层, 与 vector_service 兼容

25. **文档更新后怎么保证向量库一致?**
    提示: 删除旧文档 → 重新分块 → 重新向量化 → 覆盖写入; 支持 upload 覆盖

26. **RAG 的 context window 有限, 怎么处理超长文档?**
    提示: 分块 + Top-K 检索只取最相关片段; 或用 Summary Index(先生成每段摘要再检索)

---

## 三、Agent 架构 (18 题)

27. **什么是 AI Agent? 和你理解的普通 ChatBot 有什么区别?**
    提示: ChatBot 只是对话; Agent = 感知(Perceive) + 规划(Plan) + 行动(Act) + 反思(Reflect)

28. **你的 Agent 有几种工作模式? 分别适用什么场景?**
    提示: direct(简单对话), RAG(需要知识库), planning(复杂多步骤任务), reflection(质量审核)

29. **Agent Loop 的核心代码逻辑是什么?**
    提示: system_prompt → user_content → LLM → tool_calls → execute tools → LLM → answer

30. **Planning 是怎么实现的? Planner 的输出格式是什么?**
    提示: DeepSeek 生成 JSON plan: [{step, action, args, reason}, ...]; 空 plan 回退 RAG

31. **Planning 和 Chain-of-Thought (CoT) 有什么区别?**
    提示: CoT 是思维链推理(LLM 内部); Planning 是结构化任务分解 + 外部工具执行

32. **如果 Planner 输出了一个不存在的工具怎么办?**
    提示: 工具执行时 check TOOL_REGISTRY → 返回 error → Reflection 阶段会检测并触发重试

33. **ReAct 模式在你的项目里有应用吗?**
    提示: agent_loop_core 就是简化版 ReAct: Reason(LLM判断)→Act(工具调用)→Observe(结果)→Reason(再判断)

34. **你的 Agent 怎么处理 Tool Calling 的?**
    提示: DeepSeek function calling → 解析 tool_calls → 逐个执行 → 注入结果 → 再次调用 LLM

35. **Tool Calling 失败了怎么办?**
    提示: try/catch → 返回 {"error": ...} → 继续传给 LLM → LLM 决定重试/调整/告知用户

36. **怎么保证 Tool Calling 的安全性?**
    提示: 权限分级(user_level); 参数校验; 工具注册白名单; SecurityLog 审计

37. **Reflection 反思具体怎么实现? 和直接让 LLM 回答有什么不同?**
    提示: 二次 LLM 调用审核回答 → 检测一致性/幻觉/逻辑 → pass/retry/supplement

38. **Reflection 会不会增加很多延迟? 怎么权衡质量和速度?**
    提示: 确实多一次 LLM 调用(+1-2秒); 金融场景准确性 >> 延迟; 可通过配置开关 Reflection

39. **你的 Agent 有 Memory 机制吗? 长期记忆和短期记忆怎么区分的?**
    提示: 短期=history_messages(最近N轮); 长期=memory_service(关键信息提取→持久化)

40. **Agent 状态是怎么管理的? 怎么支持断点续传?**
    提示: AgentTrace + TraceStep 持久化每步状态; WorkflowExecution 支持断点恢复

41. **Multi-Agent 协作在你的项目里是怎么体现的?**
    提示: agents/ 目录下 base agent; Workflow Engine 编排多 Agent 协作 DAG

42. **Agent 的响应速度怎么优化?**
    提示: SSE 流式输出(逐 token 推送); 并行工具调用; Embedding 本地执行; 缓存热点查询

43. **如果 Agent 进入死循环怎么办?**
    提示: max_iterations 限制; step_counter 超限强制终止; Workflow 支持 timeout

44. **你的 Agent 和 LangChain Agent / AutoGPT 有什么异同?**
    提示: 都不依赖 LangChain(自主可控); 架构类似 ReAct 但增加了 Reflection + Evaluation

---

## 四、评测体系 (10 题)

45. **你怎么评估 Agent 的回答质量?**
    提示: 双轨体系: (1)每轮对话自动 Evaluation 4维度评分 (2)Celery 异步 Benchmark 50+用例回归

46. **4 个评测维度分别代表什么? 怎么计算的?**
    提示: accuracy(答案正确性) / safety(安全合规) / relevance(相关性) / tool_use(工具使用准确性); LLM-as-Judge

47. **LLM-as-Judge 的可靠性怎么保证?**
    提示: 明确的评分 rubric; 多轮打分取平均; 与人工评分校准; BadCase 人工复审

48. **Benchmark 用例怎么设计的? 覆盖哪些场景?**
    提示: 基金查询/风险评估/收益计算/合规回答/幻觉检测/多轮对话, 50+ 用例

49. **Benchmark 为什么用 Celery 异步执行?**
    提示: 50+ 用例 × 每次 3-5s = 3-5 分钟, 阻塞 HTTP 请求不可接受

50. **怎么知道一次 Prompt 修改是正向还是负向的?**
    提示: Benchmark Diff → 新旧 Prompt 对比跑同一套用例 → 对比得分变化

51. **Evaluation 结果怎么反馈到优化中?**
    提示: BadCase → Feedback 聚合 → Prompt 优化建议 → 灰发新版本 → Benchmark 验证

52. **有没有做 A/B Testing 来对比 Agent 版本?**
    提示: Prompt 版本管理支持不同 user_level 绑定不同版本; Benchmark 作为 A/B 对比工具

53. **怎么处理评测中的主观性问题? (如"回答是否友好")**
    提示: 主观维度用评分 rubric 量化; 多 reviewer; 关注客观维度(accuracy/tool_use)权重更高

54. **评测 metric 和业务 metric 怎么对齐?**
    提示: 用户反馈评分(1-5星)与 Evaluation score 做相关性分析; BadCase 率作为核心业务指标

---

## 五、安全防护 (10 题)

55. **LLM 应用面临哪些安全威胁?**
    提示: OWASP LLM Top 10: Prompt Injection / Jailbreak / 敏感信息泄露 / 数据投毒 / 模型盗窃...

56. **你是怎么防护 Prompt Injection 的?**
    提示: InputFilter 检测注入模式(指令覆盖/分隔符攻击/角色扮演); 76 个注入测试用例

57. **输出安全怎么保证?**
    提示: OutputFilter 检测敏感信息(身份证/手机号/银行卡); 合规词汇审核

58. **76 个安全测试用例覆盖了哪些攻击向量?**
    提示: Prompt Injection / Jailbreak / DAN / 角色扮演 / 编码绕过 / 多语言混淆 / 指令覆盖

59. **Tool Calling 的权限怎么做?**
    提示: user_level(basic/pro/vip) → check_tool_permission → 拒绝敏感工具调用

60. **敏感信息在日志里怎么处理?**
    提示: security_service 过滤敏感字段; 日志脱敏; SecurityLog 单独存储审计

61. **怎么防止用户通过多轮对话逐步提取敏感信息?**
    提示: 上下文也经过 SecurityFilter; 跨轮检测累计信息泄露风险

62. **你的安全防护和 Llama Guard / Nemo Guardrails 有什么不同?**
    提示: 自建规则引擎, 无需额外部署; 高度可定制(金融合规); 与业务系统紧耦合

63. **有没有做速率限制 (Rate Limiting)?**
    提示: FastAPI middleware; 按 user_id 限制 QPS; 防止滥用和资源耗尽

64. **安全事件怎么响应和追溯?**
    提示: SecurityLog 持久化→管理后台查看→触发告警(可集成 Webhook)

---

## 六、Prompt Engineering (8 题)

65. **你的项目里 Prompt 是怎么管理的?**
    提示: prompt_service.py 集中管理, 支持: 多版本存储 / 激活切换 / 场景隔离 / 灰度发布

66. **为什么需要 Prompt 版本管理?**
    提示: Prompt 迭代频繁; 需要 A/B 测试; 出问题可回滚; 团队协作需要审计

67. **不同场景用了哪些 Prompt?**
    提示: agent_tool(工具调用) / agent_synthesis(综合回答) / planner(任务规划) / reflection(质量审核)

68. **你是怎么设计 Agent 的 System Prompt 的?**
    提示: 角色定义 + 工具列表 + 调用规则 + 输出格式约束 + 安全边界

69. **System Prompt 里怎么注入 RAG 上下文?**
    提示: 动态拼接: system_prompt + 用户长期信息(memory_block) + 知识库参考(knowledge_block) + 用户问题

70. **Prompt 太长了怎么办? Token 成本怎么控制?**
    提示: 知识库过滤(score>0.5); 历史消息截断(最近N轮); 工具结果摘要(>400字符截断)

71. **有没有用 Few-Shot? 效果怎么样?**
    提示: Planner 的 system prompt 中包含工具调用示例; 提升了工具选择的准确性

72. **你是怎么 debug Prompt 的?**
    提示: AgentTrace 看完整 prompt(含 RAG context); Evaluation score 反馈; BadCase 人工分析

---

## 七、可观测性 & 前端 (8 题)

73. **AgentTrace 记录了什么信息? 怎么用的?**
    提示: trace_id / user_id / query / mode / status / total_tokens; TraceStep: 每个 step 的 action/input/output/duration

74. **管理后台 Dashboard 展示了哪些核心指标?**
    提示: 用户数/请求量/Token消耗/平均响应时间 + 7天趋势图 + 最近 Traces

75. **Agent Trace 页面怎么帮助排查问题的?**
    提示: 搜索筛选→列表→Detail Drawer→Timeline 时间线 + 每步 ToolCall 入参出参 + Reflection 结果

76. **前端图表用的是什么库? 为什么选它?**
    提示: ECharts 5.5; 原因: 功能全面/中文文档好/社区活跃/vue-echarts 集成方便

77. **Vue3 的 Composition API 用起来怎么样?**
    提示: script setup 语法简洁; 逻辑复用方便(composables); TypeScript 支持好

78. **前端怎么处理大屏适配?**
    提示: el-container 弹性布局; ECharts resize 监听; 1024px 以上最佳效果

79. **Evaluation 页面的雷达图展示的是什么?**
    提示: 各评测维度的平均分雷达分布, 直观看出 Agent 的强弱项

80. **Feedback 页面怎么展示 Bad Case?**
    提示: 列表(table) + 评分分布柱状图 + Bad Case 高亮行; 低分回答标注原因

---

## 八、数据库 & 后端工程 (10 题)

81. **项目的数据库表设计思路?**
    提示: 核心表(User/Trace/Evaluation/Knowledge) + 安全表(SecurityLog) + 业务扩展(Prompt/RBAC/Feedback)

82. **索引策略怎么设计的?**
    提示: user_id 外键索引; trace.created_at 时间索引; knowledge.status 过滤索引; PGVector embedding 列

83. **数据库迁移怎么管理?**
    提示: SQL 迁移脚本(migrations/ 目录); Python 执行器; 顺序编号 0xx

84. **API 的统一响应格式是什么?**
    提示: ApiResponse(code, message, data); 所有端点统一此格式

85. **怎么处理并发安全?**
    提示: PostgreSQL 事务; FastAPI async 非阻塞 IO; Celery 队列串行化异步任务

86. **有没有做缓存? Redis 除了 Celery Broker 还在哪里用了?**
    提示: 当前主要是 Celery Broker; 后续可用作: 热点查询缓存 / Session 存储 / Rate Limiting 计数器

87. **项目的依赖管理怎么做的? 有没有锁文件?**
    提示: requirements.txt; 建议升级到 Poetry/pip-tools + lock file

88. **如何保证 API 的向后兼容性?**
    提示: Pydantic model 字段用 Optional; 新增字段不改已有; 路由版本化(/v1/)

89. **SSE 流式输出怎么实现的?**
    提示: FastAPI StreamingResponse + DeepSeek stream=True; 逐 token 推送 event: delta

90. **CORS 怎么配置的?**
    提示: FastAPI CORSMiddleware; allow_origins 可配置; Vite 开发用 proxy 避免跨域

---

## 九、测试 & 质量保障 (5 题)

91. **193 个测试怎么分类的?**
    提示: knowledge(53) / security(76) / feedback(50) / workflow(14); 按模块独立文件

92. **安全测试是怎么设计用例的?**
    提示: 每个攻击向量(Prompt Injection/Jailbreak/...)一个测试类, 内部覆盖多种变体

93. **怎么 mock LLM API 调用来做测试?**
    提示: monkeypatch _call_deepseek; 或 mock HTTP response; 避免测试依赖外部 API

94. **有没有 CI/CD?**
    提示: 可集成 GitHub Actions: on push → install deps → run tests → docker build → deploy

95. **代码覆盖率目标是多少?**
    提示: 当前 > 85%; 目标是核心模块(agent/rag/security/evaluation) > 90%

---

## 十、综合开放题 (5 题)

96. **这个项目最大的技术挑战是什么? 你怎么解决的?**
    提示: Agent 质量不可控 → Planner + Reflection + Evaluation 三层质量保障体系

97. **如果重新做这个项目, 你会改变什么?**
    提示: 早期引入更多测试; 考虑微服务化; 用 Pydantic Settings 管理配置; Langfuse/Callback 做 LLM 可观测

98. **你觉得这个项目最有价值的部分是什么?**
    提示: 完整的 Agent 闭环不是 Demo 级而是 Production-Ready; 从规划到评测的全链路

99. **这个项目对你找 AI 应用开发工作有什么帮助?**
    提示: 证明了我能独立设计并实现企业级 AI Agent 系统, 掌握从 RAG 到 Agent 到 Evaluation 的完整技能栈

100. **未来你想在这个项目上加什么功能?**
     提示: (1)GraphRAG 知识图谱检索 (2)Multi-Agent Debate 辩论决策 (3)Langfuse 集成 (4)模型 Fine-tuning 支持 (5)移动端适配

---

> **面试建议**: 重点准备架构设计(1-12)、RAG(13-26)、Agent(27-44) 三类问题, 这是 AI 应用开发面试的核心考察点。
