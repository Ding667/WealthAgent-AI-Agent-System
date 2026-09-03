<template>
  <div class="reports-page">
    <!-- 顶部操作栏 -->
    <section class="page-head">
      <div>
        <p class="eyebrow">FINANCIAL REPORTS</p>
        <h1>财务报告中心</h1>
        <p class="sub">基于你确认录入的真实收支、持仓与目标数据，由 AI 顾问生成结构化分析报告。</p>
      </div>
      <el-button type="primary" size="large" :loading="generating" @click="doGenerate">
        <el-icon><DocumentAdd /></el-icon>&nbsp;生成新报告
      </el-button>
    </section>

    <!-- 报告列表 -->
    <el-card ref="cardRef" shadow="never" class="list-card">
      <template #header>
        <div class="card-head">
          <span class="card-title">历史报告（{{ reports.length }}）</span>
          <el-button size="small" :icon="RefreshRight" @click="fetchReports" :loading="loading">刷新</el-button>
        </div>
      </template>

      <el-table :data="reports" stripe v-loading="loading" :height="tableHeight" empty-text="还没有报告，点击右上角「生成新报告」">
        <el-table-column prop="report_id" label="ID" width="80" />
        <el-table-column prop="query" label="分析主题" min-width="280" show-overflow-tooltip />
        <el-table-column label="总资产" min-width="180" align="right">
          <template #default="{ row }">¥{{ formatMoney(row.summary?.total_assets) }}</template>
        </el-table-column>
        <el-table-column label="净现金流" min-width="180" align="right">
          <template #default="{ row }">¥{{ formatMoney(row.summary?.net_cashflow) }}</template>
        </el-table-column>
        <el-table-column prop="created_at" label="生成时间" min-width="210">
          <template #default="{ row }">{{ fmtDate(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="110" fixed="right">
          <template #default="{ row }">
            <el-button type="primary" link size="small" @click="openDetail(row)">查看</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- 报告详情抽屉 -->
    <el-drawer
      v-model="detailVisible"
      :title="'财务报告 #' + (current?.report_id || '')"
      size="72%"
      destroy-on-close
    >
      <div v-if="current" class="report-detail">
        <div class="report-meta">
          <span>主题：{{ current.query }}</span>
          <span>生成于 {{ fmtDate(current.created_at) }}</span>
        </div>

        <!-- 结构化指标卡 -->
        <div v-if="current.summary" class="summary-cards">
          <div class="sum-item"><span>总资产</span><strong>¥{{ formatMoney(current.summary.total_assets) }}</strong></div>
          <div class="sum-item"><span>总收入</span><strong>¥{{ formatMoney(current.summary.income) }}</strong></div>
          <div class="sum-item"><span>总支出</span><strong>¥{{ formatMoney(current.summary.expense) }}</strong></div>
          <div class="sum-item"><span>净现金流</span><strong>¥{{ formatMoney(current.summary.net_cashflow) }}</strong></div>
          <div class="sum-item"><span>持仓数</span><strong>{{ current.summary.holdings_count ?? 0 }}</strong></div>
          <div class="sum-item"><span>目标数</span><strong>{{ current.summary.goals_count ?? 0 }}</strong></div>
        </div>

        <!-- Markdown 正文 -->
        <div class="report-body">
          <div class="body-title">分析正文</div>
          <div class="markdown-body" v-html="renderMarkdown(current.markdown)" />
        </div>

        <div class="report-warning">{{ current.risk_warning || '以上报告基于用户录入数据，仅供参考，不构成投资建议。' }}</div>
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import { ref, nextTick, onMounted, onUnmounted } from 'vue'
import { ElMessage } from 'element-plus'
import { DocumentAdd, RefreshRight } from '@element-plus/icons-vue'
import { marked } from 'marked'
import { getFinancialReports, generateFinancialReport } from '../api/finance'

marked.setOptions({ breaks: true, gfm: true })

const loading = ref(false)
const generating = ref(false)
const reports = ref([])
const detailVisible = ref(false)
const current = ref(null)
const cardRef = ref(null)
const tableHeight = ref(240)

/** 表格高度 = 卡片内容区剩余高度（报告多时表格内部滚动，页面保持完整） */
function updateTableHeight() {
  const card = cardRef.value?.$el
  if (!card) return
  const body = card.querySelector('.el-card__body')
  if (!body) return
  const r = body.getBoundingClientRect()
  tableHeight.value = Math.max(140, Math.floor(r.height - 40))
}

function renderMarkdown(text) {
  if (!text) return '<p>（暂无正文）</p>'
  try { return marked.parse(text) } catch { return text }
}

function formatMoney(v) {
  const n = Number(v || 0)
  return n.toLocaleString('zh-CN', { minimumFractionDigits: 0, maximumFractionDigits: 2 })
}

function fmtDate(d) {
  if (!d) return '--'
  return new Date(d).toLocaleString('zh-CN')
}

async function fetchReports() {
  loading.value = true
  try {
    const res = await getFinancialReports()
    const body = res.data || {}
    reports.value = body.reports || []
  } catch (e) {
    ElMessage.error('报告列表加载失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    loading.value = false
    await nextTick()
    updateTableHeight()
  }
}

async function doGenerate() {
  generating.value = true
  try {
    const res = await generateFinancialReport('财务状况分析')
    const body = res.data || {}
    const id = body.report_id
    ElMessage.success(id ? `报告 #${id} 已生成` : '报告已生成')
    await fetchReports()
    if (id) {
      current.value = body
      detailVisible.value = true
    }
  } catch (e) {
    ElMessage.error('生成失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    generating.value = false
  }
}

function openDetail(row) {
  current.value = row
  detailVisible.value = true
}

onMounted(() => {
  fetchReports()
  window.addEventListener('resize', updateTableHeight)
})

onUnmounted(() => {
  window.removeEventListener('resize', updateTableHeight)
})
</script>

<style scoped>
.reports-page { width: 100%; height: 100%; display: flex; flex-direction: column; }
.page-head { display: flex; justify-content: space-between; align-items: flex-end; gap: 24px; margin-bottom: 20px; flex-shrink: 0; }
.eyebrow { font-size: 12px; letter-spacing: 2px; color: #C9A961; margin: 0 0 6px; }
h1 { font-size: 24px; margin: 0 0 6px; color: #1A1A2E; }
.sub { color: #8B8378; margin: 0; font-size: 14px; }

.card-head { display: flex; justify-content: space-between; align-items: center; }
.card-title { font-weight: 600; color: #303133; }
.list-card { flex: 1; min-height: 0; display: flex; flex-direction: column; }
.list-card :deep(.el-card__body) { flex: 1; min-height: 0; overflow: hidden; }

.report-detail { display: flex; flex-direction: column; gap: 16px; }
.report-meta { display: flex; gap: 24px; font-size: 13px; color: #8B8378; }

.summary-cards { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; }
.sum-item { background: #f7f8fa; border-radius: 8px; padding: 14px 16px; }
.sum-item span { display: block; font-size: 12px; color: #8B8378; margin-bottom: 6px; }
.sum-item strong { font-size: 18px; color: #1A1A2E; font-family: 'SF Mono', Consolas, monospace; }

.report-body { border: 1px solid #eceef1; border-radius: 8px; padding: 16px 20px; }
.body-title { font-size: 13px; font-weight: 600; color: #909399; margin-bottom: 12px; }
.markdown-body :deep(h2) { font-size: 17px; color: #1A1A2E; margin: 18px 0 8px; }
.markdown-body :deep(p) { line-height: 1.8; color: #303133; font-size: 14px; margin: 6px 0; }
.markdown-body :deep(ul), .markdown-body :deep(ol) { padding-left: 20px; line-height: 1.8; }

.report-warning { font-size: 12px; color: #b8860b; background: #fdf6e3; border-radius: 6px; padding: 10px 14px; }
@media (max-width: 700px) {
  .page-head { flex-direction: column; align-items: flex-start; }
  .summary-cards { grid-template-columns: repeat(2, 1fr); }
}
</style>
