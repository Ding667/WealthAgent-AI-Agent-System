# Changelog

本文档记录 WealthAgent 项目的主要版本变更。

## [1.0.0] — 2025-08-08

### Added

- **AI Agent 系统**: 基于 DeepSeek Function Calling 的自研 Agent 框架
  - 支持 Direct / Planning / Reflection 三种执行模式
  - 6 个金融专用工具（知识检索、基金查询、风险分析、资产配置、收益计算）
  - 完整的 Agent Trace 执行追踪
- **RAG 知识库**: 基于 PostgreSQL + pgvector 的检索增强生成
  - 32 篇内置金融知识文档（5 个领域）
  - 文档上传 + 异步分块 + Embedding + 向量存储管线
  - MMR 多样性重排检索
  - 知识来源追踪与展示
- **自动评测系统**: 多维度 Agent 回答质量评估
  - 准确性 / 相关性 / 安全性 / 工具使用合理性 四维评分
  - DeepSeek 驱动的自动化评估
  - 评测趋势图表可视化
- **长期记忆**: 对话记忆自动提取与检索
- **安全体系**:
  - JWT 认证 + RBAC 权限控制
  - Prompt Injection 防护（输入/输出过滤 + Prompt Guard）
  - API 限流（Nginx 层 + FastAPI 层）
  - 金融合规输出过滤
- **监控与可观测性**:
  - Prometheus 指标采集
  - Grafana 仪表板
  - 结构化日志（JSON/Text 双模式）
- **前端**:
  - Vue3 + Element Plus + ECharts
  - SSE 流式对话 + Agent 状态可视化
  - Dashboard 仪表板 / Chat / AgentTrace / Evaluation / Knowledge / Feedback
- **部署**:
  - Docker Compose 一键编排（8 个服务）
  - Nginx 反向代理 + 限流
  - Celery 异步任务队列
