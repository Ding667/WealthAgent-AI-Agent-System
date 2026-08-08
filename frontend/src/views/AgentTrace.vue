<template>
  <div class="trace-page">
    <!-- 搜索栏 -->
    <el-card shadow="never" class="search-card">
      <el-form :inline="true" size="small">
        <el-form-item label="状态">
          <el-select v-model="filterStatus" clearable placeholder="全部" style="width: 130px">
            <el-option label="成功" value="success" />
            <el-option label="失败" value="failed" />
            <el-option label="运行中" value="running" />
          </el-select>
        </el-form-item>
        <el-form-item label="模式">
          <el-select v-model="filterMode" clearable placeholder="全部" style="width: 130px">
            <el-option label="direct" value="direct" />
            <el-option label="planning" value="planning" />
            <el-option label="reflection" value="reflection" />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="fetchTraces">查询</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <!-- Trace 列表 -->
    <el-card shadow="hover" class="list-card">
      <template #header>
        <span class="card-title">Agent 执行记录</span>
      </template>

      <el-table :data="traces" stripe v-loading="loading" @row-click="showDetail">
        <el-table-column prop="id" label="ID" width="60" />
        <el-table-column prop="query" label="Query" min-width="200" show-overflow-tooltip />
        <el-table-column prop="mode" label="模式" width="100">
          <template #default="{ row }">
            <el-tag size="small">{{ row.mode }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="90">
          <template #default="{ row }">
            <el-tag :type="statusType(row.status)" size="small">{{ row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="total_tokens" label="Tokens" width="80" />
        <el-table-column prop="created_at" label="时间" width="160">
          <template #default="{ row }">{{ fmtDate(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="80" fixed="right">
          <template #default="{ row }">
            <el-button type="primary" link size="small" @click.stop="showDetail(row)">
              详情
            </el-button>
          </template>
        </el-table-column>
      </el-table>

      <el-pagination
        v-if="total > 0"
        class="table-pagination"
        background
        layout="prev, pager, next"
        :total="total"
        :page-size="pageSize"
        v-model:current-page="page"
        @current-change="fetchTraces"
      />
    </el-card>

    <!-- Trace 详情抽屉 -->
    <el-drawer
      v-model="drawerVisible"
      title="Agent Trace 详情"
      size="50%"
      destroy-on-close
    >
      <template v-if="detail">
        <el-descriptions :column="1" border size="small" class="detail-desc">
          <el-descriptions-item label="Trace ID">{{ detail.trace_id }}</el-descriptions-item>
          <el-descriptions-item label="模式">{{ detail.mode }}</el-descriptions-item>
          <el-descriptions-item label="状态">
            <el-tag :type="statusType(detail.status)">{{ detail.status }}</el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="总 Tokens">{{ detail.total_tokens }}</el-descriptions-item>
          <el-descriptions-item label="时间">{{ fmtDate(detail.created_at) }}</el-descriptions-item>
        </el-descriptions>

        <h4 style="margin: 16px 0 8px">用户问题</h4>
        <el-input type="textarea" :model-value="detail.query" readonly rows="3" />

        <h4 style="margin: 16px 0 8px">最终答案</h4>
        <el-input
          type="textarea"
          :model-value="finalAnswer"
          readonly
          rows="6"
          v-if="finalAnswer"
        />
        <el-empty v-else description="暂无答案数据" :image-size="40" />

        <h4 style="margin: 16px 0 8px">执行链路</h4>
        <el-timeline v-if="detail.steps?.length">
          <el-timeline-item
            v-for="step in detail.steps"
            :key="step.step_id"
            :timestamp="step.type"
            :color="stepColor(step.type)"
          >
            <div class="step-card">
              <div class="step-header">
                <el-tag size="small" :type="stepTagType(step.type)">
                  {{ step.name || step.type }}
                </el-tag>
                <span v-if="step.duration_ms" class="step-duration">{{ step.duration_ms }} ms</span>
              </div>

              <!-- Tool 调用详情 -->
              <div v-if="step.type === 'tool' && step.input" class="step-detail">
                <div class="step-label">调用参数:</div>
                <pre class="step-pre">{{ fmtJson(step.input) }}</pre>
              </div>

              <!-- Reflection 详情 -->
              <div v-if="step.type === 'reflection' && step.output" class="step-detail">
                <div class="step-label">反思结果:</div>
                <pre class="step-pre">{{ fmtJson(step.output) }}</pre>
              </div>

              <!-- 通用输出 -->
              <div v-if="step.output && step.type !== 'reflection'" class="step-detail">
                <div class="step-label">输出:</div>
                <pre class="step-pre">{{ truncateText(fmtJson(step.output), 500) }}</pre>
              </div>
            </div>
          </el-timeline-item>
        </el-timeline>
        <el-empty v-else description="暂无执行步骤数据" />
      </template>
      <el-empty v-else description="加载中..." />
    </el-drawer>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { getUserTraces, getAllTraces, getTraceDetail } from '../api/admin'

const loading = ref(false)
const errorMsg = ref('')
const traces = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const filterStatus = ref('')
const filterMode = ref('')

const drawerVisible = ref(false)
const detail = ref(null)

const finalAnswer = computed(() => {
  if (!detail.value?.steps) return ''
  const gen = detail.value.steps.find(s => s.type === 'generation')
  if (!gen?.output) return ''
  if (typeof gen.output === 'string') return gen.output
  return gen.output?.answer || gen.output?.content || JSON.stringify(gen.output)
})

function statusType(s) {
  return s === 'success' ? 'success' : s === 'failed' ? 'danger' : s === 'running' ? 'warning' : 'info'
}

function stepColor(type) {
  const map = { planner: '#409EFF', memory: '#67C23A', rag: '#E6A23C', tool: '#F56C6C', generation: '#909399', reflection: '#722ED1' }
  return map[type] || '#909399'
}

function stepTagType(type) {
  const map = { planner: '', memory: 'success', rag: 'warning', tool: 'danger', generation: 'info', reflection: '' }
  return map[type] || 'info'
}

function fmtDate(d) {
  if (!d) return '--'
  return new Date(d).toLocaleString('zh-CN')
}

function fmtJson(v) {
  if (!v) return ''
  try {
    return typeof v === 'string' ? JSON.stringify(JSON.parse(v), null, 2) : JSON.stringify(v, null, 2)
  } catch {
    return String(v)
  }
}

function truncateText(t, max) {
  return t?.length > max ? t.slice(0, max) + '...' : t
}

async function fetchTraces() {
  loading.value = true
  try {
    const params = { limit: pageSize, offset: (page.value - 1) * pageSize }
    if (filterStatus.value) params.status = filterStatus.value
    if (filterMode.value) params.mode = filterMode.value

    const { data } = await getUserTraces(params)
    if (data?.code === 200) {
      traces.value = data.data?.traces ?? []
      total.value = data.data?.count ?? 0
    }
  } catch (e) {
    console.warn('Traces fetch failed:', e.message)
    ElMessage.warning('加载 Trace 列表失败')
  } finally {
    loading.value = false
  }
}

async function showDetail(row) {
  drawerVisible.value = true
  detail.value = null
  try {
    const { data } = await getTraceDetail(row.id)
    detail.value = data?.code === 200 ? data.data : data
  } catch (e) {
    console.warn('Trace detail fetch failed:', e.message)
    detail.value = row
  }
}

onMounted(fetchTraces)
</script>

<style scoped>
.trace-page {
  max-width: 1400px;
}

.search-card {
  margin-bottom: 16px;
}

.card-title {
  font-weight: 600;
  color: #303133;
}

.table-pagination {
  margin-top: 16px;
  justify-content: flex-end;
}

.step-card {
  padding: 8px 0;
}

.step-header {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 6px;
}

.step-duration {
  font-size: 12px;
  color: #909399;
}

.step-detail {
  margin-top: 6px;
}

.step-label {
  font-size: 12px;
  color: #909399;
  margin-bottom: 4px;
}

.step-pre {
  background: #f5f7fa;
  border-radius: 4px;
  padding: 8px 12px;
  font-size: 12px;
  max-height: 200px;
  overflow: auto;
  white-space: pre-wrap;
  word-break: break-all;
  margin: 0;
}

.detail-desc {
  margin-bottom: 12px;
}
</style>
