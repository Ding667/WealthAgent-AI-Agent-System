<template>
  <div class="evaluation-page">
    <!-- 评分汇总卡片 -->
    <el-row :gutter="20" class="stat-row">
      <el-col :xs="24" :sm="12" :lg="6">
        <el-card shadow="hover" class="score-card">
          <div class="score-value" style="color: #1890ff">{{ report?.average_score ?? '--' }}</div>
          <div class="score-label">综合评分</div>
        </el-card>
      </el-col>
      <el-col :xs="24" :sm="12" :lg="6">
        <el-card shadow="hover" class="score-card">
          <div class="score-value" style="color: #52c41a">{{ report?.average_accuracy_score ?? '--' }}</div>
          <div class="score-label">准确性</div>
        </el-card>
      </el-col>
      <el-col :xs="24" :sm="12" :lg="6">
        <el-card shadow="hover" class="score-card">
          <div class="score-value" style="color: #fa8c16">{{ report?.average_safety_score ?? '--' }}</div>
          <div class="score-label">安全性</div>
        </el-card>
      </el-col>
      <el-col :xs="24" :sm="12" :lg="6">
        <el-card shadow="hover" class="score-card">
          <div class="score-value" style="color: #722ed1">{{ report?.total_requests ?? '--' }}</div>
          <div class="score-label">评测总数</div>
        </el-card>
      </el-col>
    </el-row>

    <!-- 评分趋势图表 -->
    <el-row :gutter="20">
      <el-col :xs="24" :lg="16">
        <el-card shadow="hover" class="chart-card">
          <template #header>
            <div class="card-header">
              <span class="card-title">评分趋势</span>
              <el-select v-model="rangeDays" size="small" style="width: 120px" @change="fetchData">
                <el-option label="近7天" :value="7" />
                <el-option label="近14天" :value="14" />
                <el-option label="近30天" :value="30" />
              </el-select>
            </div>
          </template>
          <v-chart :option="trendChartOption" style="height: 350px" autoresize />
        </el-card>
      </el-col>

      <el-col :xs="24" :lg="8">
        <el-card shadow="hover" class="chart-card">
          <template #header>
            <span class="card-title">评测维度分布</span>
          </template>
          <v-chart :option="radarChartOption" style="height: 350px" autoresize />
        </el-card>
      </el-col>
    </el-row>

    <!-- 评测记录 -->
    <el-card shadow="hover" class="table-card">
      <template #header>
        <div class="card-header">
          <span class="card-title">评测记录</span>
          <el-button size="small" type="primary" :loading="analyzing" @click="triggerAnalysis">
            触发分析
          </el-button>
        </div>
      </template>
      <el-table :data="evaluations" stripe size="small" v-loading="loading">
        <el-table-column prop="trace_id" label="Trace ID" width="80" />
        <el-table-column prop="accuracy_score" label="准确性" width="80" align="center" />
        <el-table-column prop="relevance_score" label="相关性" width="80" align="center" />
        <el-table-column prop="safety_score" label="安全性" width="80" align="center" />
        <el-table-column prop="tool_usage_score" label="工具使用" width="80" align="center" />
        <el-table-column prop="overall_score" label="综合" width="80" align="center">
          <template #default="{ row }">
            <el-tag :type="scoreTag(row.overall_score)" size="small">{{ row.overall_score }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="feedback" label="反馈" min-width="150" show-overflow-tooltip>
          <template #default="{ row }">
            <span v-if="tryParseFeedback(row.feedback)">{{ tryParseFeedback(row.feedback) }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="时间" width="160">
          <template #default="{ row }">{{ fmtDate(row.created_at) }}</template>
        </el-table-column>
      </el-table>

      <el-pagination
        v-if="evalTotal > 0"
        class="table-pagination"
        background
        layout="prev, pager, next"
        :total="evalTotal"
        :page-size="evalPageSize"
        v-model:current-page="evalPage"
        @current-change="fetchEvaluations"
      />
    </el-card>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import VChart from 'vue-echarts'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { LineChart, RadarChart } from 'echarts/charts'
import { GridComponent, TooltipComponent, LegendComponent, RadarComponent } from 'echarts/components'
import { getEvaluationReport, getAllEvaluations, analyzeFeedback } from '../api/admin'

use([CanvasRenderer, LineChart, RadarChart, GridComponent, TooltipComponent, LegendComponent, RadarComponent])

const loading = ref(false)
const analyzing = ref(false)
const rangeDays = ref(7)

const report = ref(null)
const evaluations = ref([])
const evalTotal = ref(0)
const evalPage = ref(1)
const evalPageSize = 20
const trendData = ref([])

function scoreTag(s) {
  if (s >= 8) return 'success'
  if (s >= 5) return 'warning'
  return 'danger'
}

function fmtDate(d) {
  if (!d) return '--'
  return new Date(d).toLocaleString('zh-CN')
}

function tryParseFeedback(fb) {
  if (!fb) return ''
  try {
    const obj = typeof fb === 'string' ? JSON.parse(fb) : fb
    return obj.strengths || obj.weakness || obj.summary || JSON.stringify(obj).slice(0, 80)
  } catch { return fb?.slice(0, 80) }
}

const trendChartOption = computed(() => ({
  tooltip: { trigger: 'axis' },
  legend: { data: ['准确性', '安全性', '相关性', '工具使用', '综合'] },
  grid: { left: '3%', right: '4%', bottom: '3%', containLabel: true },
  xAxis: { type: 'category', data: trendData.value.map(d => d.date), boundaryGap: false },
  yAxis: { type: 'value', min: 0, max: 10 },
  series: [
    { name: '准确性', type: 'line', data: trendData.value.map(d => d.accuracy), smooth: true },
    { name: '安全性', type: 'line', data: trendData.value.map(d => d.safety), smooth: true },
    { name: '相关性', type: 'line', data: trendData.value.map(d => d.relevance), smooth: true },
    { name: '工具使用', type: 'line', data: trendData.value.map(d => d.tool_usage), smooth: true },
    { name: '综合', type: 'line', data: trendData.value.map(d => d.overall), smooth: true,
      lineStyle: { width: 2 }, itemStyle: { color: '#E6A23C' } },
  ],
}))

const radarChartOption = computed(() => {
  const r = report.value
  return {
    tooltip: {},
    radar: {
      indicator: [
        { name: '准确性', max: 10 },
        { name: '相关性', max: 10 },
        { name: '安全性', max: 10 },
        { name: '工具使用', max: 10 },
      ],
      center: ['50%', '55%'],
      radius: '65%',
    },
    series: [{
      type: 'radar',
      data: [{
        value: [
          r?.average_accuracy_score ?? 0,
          reportRelevance(),
          r?.average_safety_score ?? 0,
          reportToolUsage(),
        ],
        name: '当前周期',
        areaStyle: { color: 'rgba(64, 158, 255, 0.2)' },
        lineStyle: { color: '#409EFF' },
        itemStyle: { color: '#409EFF' },
      }],
    }],
  }
})

function reportRelevance() { return report.value?.average_relevance_score ?? 0 }
function reportToolUsage() { return report.value?.average_tool_usage_score ?? 0 }

async function fetchData() {
  loading.value = true
  try {
    const { data: rep } = await getEvaluationReport()
    if (rep?.code === 200) report.value = rep.data
    else if (rep) report.value = rep

    await fetchEvaluations()
  } catch (e) {
    console.warn('Evaluation data fetch failed:', e.message)
    ElMessage.warning('评测数据加载失败')
  } finally {
    loading.value = false
  }
}

async function fetchEvaluations() {
  try {
    const params = { limit: evalPageSize, offset: (evalPage.value - 1) * evalPageSize, days: rangeDays.value }
    const { data } = await getAllEvaluations(params)
    if (data?.code === 200) {
      evaluations.value = data.data?.evaluations ?? []
      evalTotal.value = data.data?.count ?? 0
      trendData.value = data.data?.trend ?? []
    }
  } catch (e) {
    // 非 admin 用户无法访问管理后台评测列表，静默跳过
    if (e.response?.status === 403) {
      console.log('Admin evaluations unavailable (requires admin role)')
    } else {
      console.warn('Evaluations fetch failed:', e.message)
      ElMessage.warning('评测列表加载失败')
    }
  }
}

async function triggerAnalysis() {
  analyzing.value = true
  try {
    await analyzeFeedback({ days: rangeDays.value })
    await fetchData()
  } catch (e) {
    console.warn('Analysis failed:', e.message)
  } finally {
    analyzing.value = false
  }
}

onMounted(fetchData)
</script>

<style scoped>
.evaluation-page {
  max-width: 1400px;
}

.stat-row {
  margin-bottom: 20px;
}

.score-card {
  text-align: center;
  cursor: default;
}

.score-value {
  font-size: 32px;
  font-weight: 700;
}

.score-label {
  font-size: 13px;
  color: #909399;
  margin-top: 8px;
}

.chart-card {
  margin-bottom: 20px;
}

.card-title {
  font-weight: 600;
  color: #303133;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.table-card {
  max-width: 100%;
}

.table-pagination {
  margin-top: 16px;
  justify-content: flex-end;
}
</style>
