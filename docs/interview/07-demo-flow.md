# WealthAgent 项目演示流程

## 演示目标

在 10 分钟内展示 WealthAgent 的核心能力: Agent Planning + Tool Calling + Reflection + RAG + Evaluation,
以及管理后台的全链路可观测性。

---

## 演示准备 (演示前)

### 环境确认
```bash
# 1. 启动全部服务
docker compose up -d

# 2. 确认服务健康
curl http://localhost:8000/api/health

# 3. 预上传一份知识库文档 (演示用)
curl -X POST http://localhost:8000/api/knowledge/upload \
  -F "file=@docs/finance_guide.pdf"
```

### 浏览器准备
- 打开两个 Tab:
  - **Tab 1**: http://localhost:8000/docs (API 文档)
  - **Tab 2**: http://localhost:5173 (管理后台)

---

## 演示脚本 (10 分钟)

### [0:00 — 1:00] 开场: 项目定位 (1分钟)

**话术**:
> WealthAgent 是一个面向财富管理场景的企业级 AI Agent 平台。
> 它不像普通 ChatBot 只能简单问答, 而是实现了完整的 Planning → Tool Calling → Reflection → Evaluation 闭环。
> 也就是: AI 先规划要做哪些步骤, 然后调用真实金融工具获取数据, 再自我反思检查质量, 最后自动评分。

**操作**:
- 打开管理后台 Dashboard 页面, 展示整体数据概览
- 快速滚过: 用户数/请求量/Token消耗/响应时间 4 个统计卡片

---

### [1:00 — 3:30] 核心演示 #1: Agent Planning + Tool Calling (2.5分钟)

**话术**:
> 假设用户问一个复杂问题: "帮我分析一下华夏大盘精选基金的风险, 并计算如果投资10万持有一年的预期收益。"

**操作步骤**:

**Step 1 — API 演示** (Tab 1: Swagger)
```
POST /api/chat
{
  "query": "帮我分析一下华夏大盘精选基金的风险, 并计算如果投资10万持有一年的预期收益"
}
```

**Step 2 — 展示返回结果**
> 返回的 response 里包含:
> - plan: Planner 把问题拆成了 3 步 (查基金 → 风险评估 → 收益计算)
> - step_results: 每步的工具调用结果
> - mode: "planning" 说明走了 Planning 模式

**Step 3 — SSE 流式演示** (可选)
```
POST /api/chat/stream  (浏览器直接访问看效果)
```
> 展示流式逐字输出效果, 用户体感好

**关键点**:
- 强调 Planning 自动拆解任务 (不是手写 if-else)
- 强调工具真实调用了 API (有返回数据)
- 强调 Planning 失败时自动回退 RAG 模式 (graceful degradation)

---

### [3:30 — 5:30] 核心演示 #2: RAG 知识库 (2分钟)

**话术**:
> 金融 AI 不能只靠大模型的内置知识, 需要有专业知识库。
> 我们自建了完整的 RAG 管线: 文档上传 → 自动分块 → 向量化 → 语义搜索。

**操作步骤**:

**Step 1 — 上传文档** (Tab 1: Swagger)
```
POST /api/knowledge/upload
选择文件: finance_strategy.md  (或任意 TXT/PDF)
```

**Step 2 — 知识库列表** (Tab 2: Knowledge 页面)
> 展示: 文档列表, 状态(ready), chunk_count, 创建时间

**Step 3 — RAG 调用**
```
POST /api/chat
{
  "query": "根据公司的投资策略, 应该怎么配置资产?"
}
```
> 回答中引用知识库内容: "根据您上传的投资策略文档..."

**关键点**:
- Parse → Split → Embed → Search 四步链路
- PGVector 本地存储, 数据不出域
- 支持 PDF/TXT/MD 三种格式

---

### [5:30 — 7:00] 核心演示 #3: Agent Trace 全链路追踪 (1.5分钟)

**话术**:
> Agent 调用是黑盒吗? 不, 我们记录了每一次对话的完整执行链路。

**操作步骤** (Tab 2: Agent Trace 页面):

**Step 1 — Trace 列表**
> 展示: 最近的对话记录, 可按 status/mode 筛选, 分页浏览

**Step 2 — 点开一条 Trace → Detail Drawer**
> 展示:
> - 基本信息: user_id / mode(planning) / status(success) / tokens
> - 用户问题原文
> - Timeline 时间线:
>   - 🔵 plan: Planner 生成的步骤列表 (step1/2/3)
>   - 🟢 tool_call: fund_tool → 输入参数 + 返回结果
>   - 🟠 reflection: 审核通过/pass
>   - 🟣 evaluation: 评分 (accuracy: 4.5/5 等)

**关键点**:
- 每一步都可展开查看详情 (工具入参出参)
- Reflection 的审核结论和理由
- 这是 Debug Agent 问题的核心工具

---

### [7:00 — 8:30] 核心演示 #4: Evaluation 评测 + Feedback (1.5分钟)

**话术**:
> 怎么量化 Agent 的质量? 我们有两套评测机制。

**Tab 2: Evaluation 页面**
> 展示:
> - 4 个评分维度卡片 (准确性/安全性/相关性/工具使用)
> - 趋势折线图 (随时间变化, 可以看到 Prompt 优化后的提升)
> - 雷达图 (一眼看出哪个维度是短板)

**Tab 2: Feedback 页面**
> 展示:
> - 用户评分分布 (1-5星柱状图)
> - Bad Case 列表 (低分回答, 带原因标注)
> - → 点击"触发分析"生成 Prompt 优化建议

**关键点**:
- Evaluation 是自动的(每轮对话后), 不需要人工
- Benchmark 是异步的(50+用例), 用于回归测试
- Feedback → BadCase → Prompt 优化形成闭环

---

### [8:30 — 10:00] 总结 + Q&A (1.5分钟)

**话术**:
> 总结一下 WealthAgent 的核心亮点:
>
> 1. **Planning + Execution 分离** — 不是简单的 Chat, 而是真正的任务分解和工具调用
> 2. **自建 RAG Pipeline** — 不依赖 LangChain, 完全自主可控
> 3. **Reflection 反思机制** — 自动检测幻觉, 提高金融回答准确性
> 4. **双轨评测** — 自动 Evaluation + Benchmark 回归测试
> 5. **全链路可观测** — 每次 Agent 调用全程可追溯
> 6. **生产就绪** — Docker 一键部署, 193 测试, Type Hints 全覆盖
>
> 这是我从 0 到 1 独立开发完成的, 涵盖了 AI Agent 应用开发的完整技能栈。

**收尾操作**:
- 回到 Dashboard, 用 ECharts 趋势图做视觉收尾

---

## 演示技巧

### 如果某个功能报错...
- 提前准备好截图作为 Fallback
- 或者直接跳到下一个功能, 技术 Demo 有小 bug 很正常

### 控制时间
- **2-3-1.5-1.5-1.5** 节奏: 核心功能(Agent+RAG)占 5 分钟, 其余辅助功能各 1.5 分钟
- 全程控制在 10 分钟内, 留 2-3 分钟给面试官提问

### 突出自己做的
- 每提到一个功能, 补一句 "这个是我从 0 到 1 实现的"
- 技术细节点到为止, 等面试官追问再展开

### 视觉化
- 管理后台就是最好的可视化工具
- API Swagger 展示技术能力
- 不用 PPT, 直接用项目演示
