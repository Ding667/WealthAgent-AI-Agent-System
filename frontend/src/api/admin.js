import http from './http'

/** 获取 Dashboard 聚合统计数据 */
export function getDashboardStats() {
  return http.get('/admin/dashboard')
}

/** 获取所有 Traces（管理端，需要 admin 权限） */
export function getAllTraces(params = {}) {
  return http.get('/admin/traces', { params })
}

/** 获取当前用户的 Traces（无需 admin 权限） */
export function getUserTraces(params = {}) {
  return http.get('/traces', { params })
}

/** 获取单条 Trace 详情 */
export function getTraceDetail(traceId) {
  return http.get(`/traces/${traceId}`)
}

/** 获取所有评测数据 */
export function getAllEvaluations(params = {}) {
  return http.get('/admin/evaluations', { params })
}

/** 获取评测报告 */
export function getEvaluationReport() {
  return http.get('/evaluation/report/latest').catch(() => ({ data: null }))
}

/** 获取知识库文档列表 */
export function getKnowledgeList() {
  return http.get('/knowledge')
}

/** 上传知识库文档（异步处理） */
export function uploadKnowledge(file) {
  const form = new FormData()
  form.append('file', file)
  return http.post('/knowledge/upload', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
}

/** 上传知识库文档（同步处理，兼容旧接口） */
export function uploadKnowledgeSync(file) {
  const form = new FormData()
  form.append('file', file)
  return http.post('/knowledge/upload-sync', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
}

/** 获取知识库统计数据 */
export function getKnowledgeStats() {
  return http.get('/knowledge/stats')
}

/** 查询单个文档处理状态 */
export function getKnowledgeDocStatus(docId) {
  return http.get(`/knowledge/${docId}/status`)
}

/** 获取文档分块内容预览 */
export function getKnowledgeChunks(docId, limit = 10) {
  return http.get(`/knowledge/${docId}/chunks`, { params: { limit } })
}

/** 删除知识库文档 */
export function deleteKnowledge(id) {
  return http.delete(`/knowledge/${id}`)
}

/** 获取反馈列表 */
export function getFeedbackList(params = {}) {
  return http.get('/feedback/bad-cases', { params })
}

/** 获取反馈统计 */
export function getFeedbackStats() {
  return http.get('/feedback/stats')
}

/** 分析反馈 */
export function analyzeFeedback(payload = {}) {
  return http.post('/feedback/analyze', payload || {})
}

export function getPrompts(params = {}) { return http.get('/prompts', { params }) }
export function getWorkflows() { return http.get('/workflows') }
export function getSecurityStats() { return http.get('/admin/security/stats') }
export function getSecurityLogs(params = {}) { return http.get('/admin/security/logs', { params }) }
export function getUsage() { return http.get('/usage') }

// ============================================================
// 管理后台 V2 API（admin_v2.py）
// ============================================================

/** 获取用户列表（分页） */
export function getUsers(params = {}) {
  return http.get('/admin/v2/users', { params })
}

/** 更新用户角色 */
export function updateUserRole(userId, role) {
  return http.put(`/admin/v2/users/${userId}/roles`, { role })
}

/** 删除用户 */
export function deleteUser(userId) {
  return http.delete(`/admin/v2/users/${userId}`)
}

/** 获取用户详情（Token用量 + 聊天记录 + 用户画像） */
export function getUserDetail(userId) {
  return http.get(`/admin/v2/users/${userId}`)
}

/** 创建用户 */
export function createUser(body) {
  return http.post('/admin/v2/users', body)
}

/** 更新用户信息 */
export function updateUser(userId, body) {
  return http.put(`/admin/v2/users/${userId}`, body)
}

/** 获取 API Key 列表 */
export function getApiKeys() {
  return http.get('/admin/v2/api-keys')
}

/** 更新 API Key */
export function updateApiKey(body) {
  return http.put('/admin/v2/api-keys', body)
}

/** 获取所有 RAG 文档（跨用户） */
export function getAllRagDocuments(params = {}) {
  return http.get('/admin/v2/rag/documents', { params })
}

/** 删除 RAG 文档（跨用户） */
export function deleteRagDocument(docId) {
  return http.delete(`/admin/v2/rag/documents/${docId}`)
}

/** 管理员上传文档到指定用户的知识库 */
export function uploadRagDocument(formData) {
  return http.post('/admin/v2/rag/documents/upload', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
}

/** 获取文档分块内容预览（管理员） */
export function getRagDocumentChunks(docId, limit = 50) {
  return http.get(`/admin/v2/rag/documents/${docId}/chunks`, { params: { limit } })
}

/** 获取 RAG 知识库全局统计 */
export function getRagStats() {
  return http.get('/admin/v2/rag/stats')
}

/** 获取所有已注册工具 */
export function getAllTools() {
  return http.get('/admin/v2/tools')
}

/** 创建自定义工具 */
export function createCustomTool(body) {
  return http.post('/admin/v2/tools', body)
}

/** 更新自定义工具 */
export function updateCustomTool(toolName, body) {
  return http.put(`/admin/v2/tools/${toolName}`, body)
}

/** 删除内置或自定义工具（后端使用逻辑删除） */
export function deleteTool(toolName) {
  return http.delete(`/admin/v2/tools/${toolName}`)
}

/** 兼容旧调用方：删除自定义工具 */
export const deleteCustomTool = deleteTool

/** 通过 .md 文件上传自定义工具 */
export function uploadToolByMd(file) {
  const form = new FormData()
  form.append('file', file)
  return http.post('/admin/v2/tools/upload', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
}

/** 获取系统日志 */
export function getSystemLogs(params = {}) {
  return http.get('/admin/v2/logs', { params })
}

/** 获取单条统一系统日志详情（ID 格式：system:<id> 或 security:<id>） */
export function getSystemLogDetail(id) {
  return http.get(`/admin/v2/logs/${encodeURIComponent(id)}`)
}

/** 获取统一系统日志统计 */
export function getSystemLogStats(params = {}) {
  return http.get('/admin/v2/logs/stats', { params })
}

/** 获取用户活跃度统计（DAU/WAU） */
export function getUserActivity() {
  return http.get('/admin/v2/user-activity')
}

/** 获取 Agent 性能数据（响应时间/Token消耗/错误率） */
export function getAgentPerformance() {
  return http.get('/admin/v2/agent-performance')
}

/** 获取对话洞察数据（对话质量+工具分析+知识库统计+财务概览） */
export function getConversationInsights() {
  return http.get('/admin/v2/conversation-insights')
}
