/**
 * 财务与个性化能力 API：财富仪表盘 / 财务报告 / AI 记忆 / 我的工具。
 * 复用统一 http 实例（自动携带 JWT token）。
 */
import http from './http'

// ============================================================
// 财务数据（财富仪表盘）
// ============================================================

/** 获取当前用户财务数据快照（资产/持仓/收支/目标 + summary） */
export function getFinancialData() {
  return http.get('/financial-data')
}

// ============================================================
// 财务报告
// ============================================================

/** 获取财务报告列表 */
export function getFinancialReports() {
  return http.get('/financial-reports')
}

/** 生成一份新的财务分析报告（LLM 生成可能耗时，覆盖默认超时） */
export function generateFinancialReport(query = '财务状况分析') {
  return http.post('/financial-reports', null, { params: { query }, timeout: 180000 })
}

// ============================================================
// AI 记忆
// ============================================================

/** 获取当前用户全部记忆 */
export function getMemories() {
  return http.get('/memory')
}

/** 新增/更新一条记忆 */
export function createMemory(content, memoryType = 'general') {
  return http.post('/memory', null, { params: { content, memory_type: memoryType } })
}

/** 删除指定记忆 */
export function deleteMemory(id) {
  return http.delete(`/memory/${id}`)
}

// ============================================================
// 我的工具
// ============================================================

/** 获取工具列表（内置 + 自定义） */
export function getMyTools() {
  return http.get('/tools')
}

/** 创建自定义工具 */
export function createMyTool(body) {
  return http.post('/tools', body)
}

/** 更新自定义工具 / 切换内置工具状态 */
export function updateMyTool(name, body) {
  return http.put(`/tools/${name}`, body)
}

/** 逻辑删除工具 */
export function deleteMyTool(name) {
  return http.delete(`/tools/${name}`)
}
