# Contributing to WealthAgent

感谢你对 WealthAgent 项目的关注！我们欢迎所有形式的贡献。

## 行为准则

请保持专业和尊重的沟通方式。

## 如何贡献

### 报告 Bug

1. 在 GitHub Issues 中搜索是否已有相同问题
2. 使用 Bug Report 模板创建 Issue
3. 包含以下信息：
   - 操作系统和 Docker 版本
   - 复现步骤
   - 预期行为和实际行为
   - 相关日志（后端日志、浏览器 Console）

### 提出新功能

1. 先创建 Discussion 讨论功能设计
2. 获得初步认可后创建 Feature Request Issue
3. 说明功能的使用场景和预期效果

### 提交代码

#### 分支规范

- `main` — 稳定版本，禁止直接推送
- `develop` — 开发分支
- `feature/<name>` — 新功能分支
- `fix/<name>` — Bug 修复分支
- `docs/<name>` — 文档更新分支

#### Commit 规范

使用 [Conventional Commits](https://www.conventionalcommits.org/) 格式：

```
<type>(<scope>): <subject>

feat(agent): add reflection mode
fix(eval): correct async task import
docs(readme): update quick start guide
```

类型：

- `feat` — 新功能
- `fix` — Bug 修复
- `docs` — 文档更新
- `style` — 代码格式（不影响逻辑）
- `refactor` — 重构
- `test` — 测试
- `chore` — 构建/工具

#### Pull Request 流程

1. Fork 本仓库
2. 创建功能分支：`git checkout -b feature/my-feature`
3. 提交代码：`git commit -m "feat: add my feature"`
4. 推送分支：`git push origin feature/my-feature`
5. 创建 Pull Request 到 `develop` 分支
6. 等待 Code Review

#### 代码规范

- Python: 遵循 PEP 8，使用 4 空格缩进
- Vue: 遵循 Vue 3 Style Guide，使用 Composition API
- 保持代码风格与现有代码一致
- 添加必要的注释和日志

## 项目结构

```
WealthAgent/
├── backend/          # FastAPI 后端
│   ├── app/
│   │   ├── api/routes/    # API 路由层
│   │   ├── services/      # 业务服务层
│   │   ├── db/            # ORM 模型
│   │   └── core/          # 配置/日志
│   └── migrations/        # SQL 迁移脚本
├── frontend/         # Vue3 前端
│   └── src/views/         # 页面组件
├── knowledge_base/   # 知识库文档
└── docs/             # 项目文档
```

## 开发环境搭建

```bash
# 后端
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload

# 前端
cd frontend
npm install
npm run dev

# Docker
docker compose up -d
```

## Issue 规范

- 使用清晰的标题描述问题
- 提供复现步骤或截图
- 标注相关模块标签（agent, rag, eval, frontend, docker）

## 联系方式

如有问题，请在 GitHub Issues 中提出。
