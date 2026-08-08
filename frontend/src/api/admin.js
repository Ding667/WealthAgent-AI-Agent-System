import http from './http'

/** 获取 Dashboard 聚合统计数据 */
export function getDashboardStats() {
  return http.get('/admin/dashboard')
}

/** 获取所有用户列表 */
export function getUsers() {
  return http.get('/users').then(r => r.data?.data || [])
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
