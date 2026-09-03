<template>
  <div class="admin-logs">
    <div class="page-header">
      <div>
        <h2 class="page-title">系统日志</h2>
        <p class="page-subtitle">统一查看系统事件与安全审计记录</p>
      </div>
      <el-button :icon="RefreshRight" :loading="loading" @click="fetchLogs()">刷新</el-button>
    </div>

    <el-card shadow="never" class="filter-card">
      <el-form :model="filters" inline @submit.prevent>
        <el-form-item label="时间">
          <el-date-picker
            v-model="dateRange"
            type="daterange"
            value-format="YYYY-MM-DD"
            range-separator="至"
            start-placeholder="开始日期"
            end-placeholder="结束日期"
            :clearable="true"
            @change="fetchLogs(true)"
          />
        </el-form-item>
        <el-form-item label="近">
          <el-select v-model="filters.days" class="days-select" @change="fetchLogs(true)">
            <el-option label="7 天" :value="7" />
            <el-option label="30 天" :value="30" />
            <el-option label="90 天" :value="90" />
            <el-option label="365 天" :value="365" />
          </el-select>
        </el-form-item>
        <el-form-item label="分类">
          <el-select v-model="filters.category" clearable placeholder="全部分类" @change="fetchLogs(true)">
            <el-option label="管理员" value="admin" />
            <el-option label="认证" value="auth" />
            <el-option label="Tool" value="tool" />
            <el-option label="Agent" value="agent" />
            <el-option label="RAG" value="rag" />
            <el-option label="任务" value="task" />
            <el-option label="系统" value="system" />
            <el-option label="安全" value="security" />
          </el-select>
        </el-form-item>
        <el-form-item label="级别">
          <el-select v-model="filters.severity" clearable placeholder="全部级别" @change="fetchLogs(true)">
            <el-option label="信息" value="info" />
            <el-option label="警告" value="warning" />
            <el-option label="错误" value="error" />
            <el-option label="严重" value="critical" />
            <el-option label="高风险" value="high" />
          </el-select>
        </el-form-item>
        <el-form-item label="结果">
          <el-select v-model="filters.status" clearable placeholder="全部结果" @change="fetchLogs(true)">
            <el-option label="开始" value="started" />
            <el-option label="成功" value="success" />
            <el-option label="失败" value="failed" />
            <el-option label="拒绝" value="rejected" />
            <el-option label="超时" value="timeout" />
            <el-option label="部分完成" value="partial" />
          </el-select>
        </el-form-item>
        <el-form-item label="操作者">
          <el-input v-model="filters.actor_user_id" class="id-input" clearable placeholder="用户 ID" @keyup.enter="fetchLogs(true)" />
        </el-form-item>
        <el-form-item label="事件">
          <el-input v-model="filters.event_code" class="event-input" clearable placeholder="event_code" @keyup.enter="fetchLogs(true)" />
        </el-form-item>
        <el-form-item label="关键词" class="keyword-item">
          <el-input v-model="filters.keyword" clearable placeholder="消息、资源或安全内容" @keyup.enter="fetchLogs(true)" />
        </el-form-item>
        <el-form-item class="filter-actions">
          <el-button type="primary" :icon="Search" @click="fetchLogs(true)">查询</el-button>
          <el-button :icon="RefreshRight" @click="resetFilters">重置</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-row :gutter="12" class="stats-row">
      <el-col :xs="12" :sm="6">
        <el-card shadow="never" class="stat-card">
          <el-statistic title="日志总数" :value="stats.total || 0" />
        </el-card>
      </el-col>
      <el-col :xs="12" :sm="6">
        <el-card shadow="never" class="stat-card">
          <el-statistic title="系统事件" :value="stats.system_total || 0" />
        </el-card>
      </el-col>
      <el-col :xs="12" :sm="6">
        <el-card shadow="never" class="stat-card">
          <el-statistic title="安全事件" :value="stats.security_total || 0" />
        </el-card>
      </el-col>
      <el-col :xs="12" :sm="6">
        <el-card shadow="never" class="stat-card warning-stat">
          <el-statistic title="失败或拒绝" :value="failureCount" />
        </el-card>
      </el-col>
    </el-row>

    <el-card shadow="never" class="list-card">
      <el-table :data="logs" stripe v-loading="loading" empty-text="暂无日志记录" table-layout="fixed">
        <el-table-column prop="occurred_at" label="时间" width="176">
          <template #default="{ row }">{{ fmtDate(row.occurred_at) }}</template>
        </el-table-column>
        <el-table-column label="级别" width="82">
          <template #default="{ row }">
            <el-tag :type="severityTag(row.severity)" size="small" effect="plain">{{ severityLabel(row.severity) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="分类" width="82">
          <template #default="{ row }">{{ categoryLabel(row.category) }}</template>
        </el-table-column>
        <el-table-column prop="event_code" label="事件" min-width="190" show-overflow-tooltip />
        <el-table-column label="操作者" width="120" show-overflow-tooltip>
          <template #default="{ row }">{{ row.actor_username || row.username || '系统' }}</template>
        </el-table-column>
        <el-table-column label="对象" min-width="145" show-overflow-tooltip>
          <template #default="{ row }">{{ objectLabel(row) }}</template>
        </el-table-column>
        <el-table-column label="结果" width="88">
          <template #default="{ row }">
            <el-tag :type="statusTag(row.status)" size="small">{{ statusLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="duration_ms" label="耗时" width="82">
          <template #default="{ row }">{{ row.duration_ms == null ? '--' : `${row.duration_ms} ms` }}</template>
        </el-table-column>
        <el-table-column label="详情" width="72" fixed="right">
          <template #default="{ row }">
            <el-tooltip content="查看详情" placement="top">
              <el-button circle text :icon="View" @click="openDetail(row.id)" />
            </el-tooltip>
          </template>
        </el-table-column>
      </el-table>
      <div class="pagination-wrap">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[20, 50, 100]"
          layout="total, sizes, prev, pager, next"
          background
          @current-change="fetchLogs"
          @size-change="fetchLogs(true)"
        />
      </div>
    </el-card>

    <el-drawer v-model="detailVisible" title="日志详情" size="min(680px, 92vw)" destroy-on-close>
      <el-skeleton v-if="detailLoading" :rows="8" animated />
      <template v-else-if="detail">
        <el-descriptions :column="2" border>
          <el-descriptions-item label="日志 ID">{{ detail.id }}</el-descriptions-item>
          <el-descriptions-item label="发生时间">{{ fmtDate(detail.occurred_at) }}</el-descriptions-item>
          <el-descriptions-item label="分类">{{ categoryLabel(detail.category) }}</el-descriptions-item>
          <el-descriptions-item label="事件">{{ detail.event_code }}</el-descriptions-item>
          <el-descriptions-item label="级别"><el-tag :type="severityTag(detail.severity)" size="small">{{ severityLabel(detail.severity) }}</el-tag></el-descriptions-item>
          <el-descriptions-item label="结果"><el-tag :type="statusTag(detail.status)" size="small">{{ statusLabel(detail.status) }}</el-tag></el-descriptions-item>
          <el-descriptions-item label="操作者">{{ detail.actor_username || detail.username || '系统' }}</el-descriptions-item>
          <el-descriptions-item label="操作者 ID">{{ detail.actor_user_id || '--' }}</el-descriptions-item>
          <el-descriptions-item label="对象">{{ objectLabel(detail) }}</el-descriptions-item>
          <el-descriptions-item label="耗时">{{ detail.duration_ms == null ? '--' : `${detail.duration_ms} ms` }}</el-descriptions-item>
          <el-descriptions-item label="请求 ID">{{ detail.request_id || '--' }}</el-descriptions-item>
          <el-descriptions-item label="Trace ID">{{ detail.trace_id || '--' }}</el-descriptions-item>
          <el-descriptions-item label="Session ID">{{ detail.session_id || '--' }}</el-descriptions-item>
          <el-descriptions-item label="错误码">{{ detail.error_code || '--' }}</el-descriptions-item>
          <el-descriptions-item label="请求路径" :span="2">{{ detail.http_method || '' }} {{ detail.http_path || '--' }}</el-descriptions-item>
          <el-descriptions-item label="消息" :span="2">{{ detail.message || '--' }}</el-descriptions-item>
        </el-descriptions>
        <div class="detail-section-title">脱敏详情</div>
        <pre class="detail-json">{{ formatDetail(detail.detail) }}</pre>
      </template>
      <el-empty v-else description="暂无详情" />
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { RefreshRight, Search, View } from '@element-plus/icons-vue'
import { getSystemLogDetail, getSystemLogs, getSystemLogStats } from '../../api/admin.js'

const loading = ref(true)
const detailLoading = ref(false)
const detailVisible = ref(false)
const detail = ref(null)
const logs = ref([])
const stats = ref({})
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const dateRange = ref([])
const filters = reactive({
  days: 7,
  category: '',
  severity: '',
  status: '',
  actor_user_id: '',
  event_code: '',
  resource_type: '',
  resource_id: '',
  keyword: '',
})

const failureCount = computed(() => {
  const byStatus = stats.value.by_status || {}
  return (byStatus.failed || 0) + (byStatus.rejected || 0) + (byStatus.timeout || 0)
})

function queryParams() {
  const params = {
    page: page.value,
    page_size: pageSize.value,
    days: filters.days,
    category: filters.category,
    severity: filters.severity,
    status: filters.status,
    event_code: filters.event_code.trim(),
    resource_type: filters.resource_type.trim(),
    resource_id: filters.resource_id.trim(),
    keyword: filters.keyword.trim(),
  }
  const actorId = Number.parseInt(filters.actor_user_id, 10)
  if (Number.isInteger(actorId) && actorId > 0) params.actor_user_id = actorId
  if (dateRange.value?.length === 2) {
    params.date_from = `${dateRange.value[0]}T00:00:00`
    params.date_to = `${dateRange.value[1]}T23:59:59`
  }
  return params
}

async function fetchLogs(resetPage = false) {
  if (resetPage) page.value = 1
  loading.value = true
  const params = queryParams()
  try {
    // 列表和统计是两个独立能力；统计接口故障时仍应保留可用的日志列表。
    const [listResult, statsResult] = await Promise.allSettled([
      getSystemLogs(params),
      getSystemLogStats(params),
    ])

    if (listResult.status === 'rejected') {
      throw listResult.reason
    }

    const listData = listResult.value.data?.data || listResult.value.data || {}
    logs.value = listData.logs || []
    total.value = listData.total || 0

    if (statsResult.status === 'fulfilled') {
      const statsData = statsResult.value.data?.data || statsResult.value.data || {}
      stats.value = statsData
    } else {
      // 统计暂不可用时清空统计卡片，避免展示上一次筛选条件的旧数字。
      stats.value = {}
      ElMessage.warning('日志列表已加载，但统计数据暂不可用')
    }
  } catch (error) {
    logs.value = []
    total.value = 0
    ElMessage.error(error?.response?.data?.message || '系统日志加载失败')
  } finally {
    loading.value = false
  }
}

function resetFilters() {
  dateRange.value = []
  Object.assign(filters, {
    days: 7, category: '', severity: '', status: '', actor_user_id: '',
    event_code: '', resource_type: '', resource_id: '', keyword: '',
  })
  fetchLogs(true)
}

async function openDetail(id) {
  detailVisible.value = true
  detailLoading.value = true
  detail.value = null
  try {
    const response = await getSystemLogDetail(id)
    detail.value = response.data?.data || response.data || null
  } catch (error) {
    ElMessage.error(error?.response?.data?.message || '日志详情加载失败')
  } finally {
    detailLoading.value = false
  }
}

function fmtDate(value) {
  if (!value) return '--'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString('zh-CN', { hour12: false })
}

function categoryLabel(value) {
  return { admin: '管理员', auth: '认证', tool: 'Tool', agent: 'Agent', rag: 'RAG', task: '任务', system: '系统', security: '安全' }[value] || value || '--'
}

function severityLabel(value) {
  return { info: '信息', warning: '警告', error: '错误', critical: '严重', low: '低', medium: '中', high: '高' }[value] || value || '--'
}

function severityTag(value) {
  return { info: 'info', low: 'info', warning: 'warning', medium: 'warning', error: 'danger', high: 'danger', critical: 'danger' }[value] || 'info'
}

function statusLabel(value) {
  return { started: '开始', success: '成功', failed: '失败', rejected: '拒绝', timeout: '超时', partial: '部分完成' }[value] || value || '--'
}

function statusTag(value) {
  return { started: 'info', success: 'success', failed: 'danger', rejected: 'warning', timeout: 'danger', partial: 'warning' }[value] || 'info'
}

function objectLabel(row) {
  if (!row?.resource_type && !row?.resource_id) return '--'
  if (!row.resource_id) return row.resource_type || '--'
  return `${row.resource_type || '对象'}#${row.resource_id}`
}

function formatDetail(value) {
  if (value == null || value === '') return '--'
  if (typeof value === 'string') return value
  try { return JSON.stringify(value, null, 2) } catch { return String(value) }
}

onMounted(() => fetchLogs())
</script>

<style scoped>
.admin-logs { width: 100%; height: 100%; display: flex; flex-direction: column; }
.page-header { flex-shrink: 0; display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; margin-bottom: 16px; }
.page-title { margin: 0; color: #1A1D2E; font-size: 22px; font-weight: 700; }
.page-subtitle { margin: 6px 0 0; color: #7A7F91; font-size: 13px; }
.filter-card, .list-card, .stat-card { border-radius: 8px; border-color: #E8EAF0; }
.filter-card { flex-shrink: 0; margin-bottom: 12px; }
.filter-card :deep(.el-card__body) { padding: 16px 18px 4px; }
.filter-card :deep(.el-form) { display: flex; flex-wrap: wrap; width: 100%; }
.filter-card :deep(.el-form-item) { margin-right: 12px; margin-bottom: 12px; }
.days-select { width: 96px; }
.id-input { width: 110px; }
.event-input { width: 190px; }
.keyword-item { flex: 1; min-width: 200px; }
.keyword-item :deep(.el-form-item__content) { width: 100%; }
.filter-actions { margin-left: auto; }
.stats-row { flex-shrink: 0; margin-bottom: 12px; }
.stat-card :deep(.el-statistic__head) { color: #7A7F91; font-size: 12px; }
.stat-card :deep(.el-statistic__content) { color: #1A1D2E; font-size: 24px; font-weight: 700; }
.warning-stat :deep(.el-statistic__content) { color: #C0392B; }
.list-card { flex: 1; min-height: 0; }
.list-card :deep(.el-card__body) { padding: 0; }
.list-card :deep(.el-table) { width: 100%; }
.list-card :deep(.el-table th.el-table__cell) { background: #F7F8FA; color: #596074; font-weight: 600; }
.list-card :deep(.el-table td.el-table__cell), .list-card :deep(.el-table th.el-table__cell) { padding: 10px 0; }
.pagination-wrap { display: flex; justify-content: flex-end; padding: 16px 18px; }
.detail-section-title { margin: 22px 0 8px; color: #1A1D2E; font-size: 14px; font-weight: 600; }
.detail-json { max-height: 360px; overflow: auto; margin: 0; padding: 12px; border: 1px solid #E8EAF0; border-radius: 6px; background: #F7F8FA; color: #3A4052; font: 12px/1.6 Consolas, 'Microsoft YaHei', monospace; white-space: pre-wrap; word-break: break-word; }
@media (max-width: 800px) {
  .page-header { align-items: stretch; flex-direction: column; }
  .filter-card :deep(.el-form-item) { width: 100%; margin-right: 0; }
  .filter-card :deep(.el-form-item .el-select), .filter-card :deep(.el-form-item .el-date-editor), .keyword-item, .event-input { width: 100%; }
  .filter-actions { margin-left: 0; }
  .pagination-wrap { justify-content: center; overflow-x: auto; }
}
</style>
