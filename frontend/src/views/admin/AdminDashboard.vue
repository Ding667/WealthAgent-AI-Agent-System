<template>
  <div class="admin-dashboard">
    <h2 class="page-title">运营仪表盘</h2>

    <!-- 统计卡片 -->
    <el-row :gutter="16" class="stats-row">
      <el-col :xs="12" :sm="6" v-for="s in statCards" :key="s.key">
        <el-card shadow="hover" class="stat-card">
          <div class="stat-body">
            <div class="stat-icon" :style="{ background: s.color }">
              <el-icon :size="20"><component :is="s.icon" /></el-icon>
            </div>
            <div class="stat-info">
              <div class="stat-value">{{ s.value }}</div>
              <div class="stat-label">{{ s.label }}</div>
            </div>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <!-- 今日概况 + 活跃度 -->
    <el-row :gutter="16" class="stats-row">
      <el-col :xs="24" :sm="8">
        <el-card shadow="hover" class="sub-card">
          <template #header><span class="card-title">今日概况</span></template>
          <div class="today-grid">
            <div class="today-item">
              <span class="today-value">{{ dashboard.today_stats?.conversations || 0 }}</span>
              <span class="today-label">今日对话</span>
            </div>
            <div class="today-item">
              <span class="today-value">{{ formatTokens(dashboard.today_stats?.tokens || 0) }}</span>
              <span class="today-label">今日 Token</span>
            </div>
            <div class="today-item">
              <span class="today-value">{{ dashboard.avg_response_ms || 0 }}ms</span>
              <span class="today-label">平均响应</span>
            </div>
          </div>
        </el-card>
      </el-col>
      <el-col :xs="24" :sm="8">
        <el-card shadow="hover" class="sub-card">
          <template #header><span class="card-title">活跃用户</span></template>
          <div class="today-grid">
            <div class="today-item">
              <span class="today-value">{{ activity.today_active_users || 0 }}</span>
              <span class="today-label">今日活跃</span>
            </div>
            <div class="today-item">
              <span class="today-value">{{ activity.total_active_users || 0 }}</span>
              <span class="today-label">总活跃用户</span>
            </div>
            <div class="today-item">
              <span class="today-value">{{ wauTrend }}</span>
              <span class="today-label">本周活跃</span>
            </div>
          </div>
        </el-card>
      </el-col>
      <el-col :xs="24" :sm="8">
        <el-card shadow="hover" class="sub-card">
          <template #header><span class="card-title">知识库概况</span></template>
          <div class="today-grid">
            <div class="today-item">
              <span class="today-value">{{ dashboard.knowledge_stats?.document_count || 0 }}</span>
              <span class="today-label">文档总数</span>
            </div>
            <div class="today-item">
              <span class="today-value">{{ dashboard.knowledge_stats?.chunk_count || 0 }}</span>
              <span class="today-label">分块总数</span>
            </div>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <!-- 性能面板：响应时间 + Token消耗 -->
    <el-row :gutter="16" class="stats-row">
      <el-col :xs="24" :sm="12">
        <el-card shadow="hover" class="chart-card">
          <template #header>
            <div class="chart-header">
              <span class="card-title">平均响应时间趋势（近30天）</span>
              <span class="card-subtitle">ms</span>
            </div>
          </template>
          <v-chart :option="responseTimeChartOption" class="perf-chart" autoresize />
        </el-card>
      </el-col>
      <el-col :xs="24" :sm="12">
        <el-card shadow="hover" class="chart-card">
          <template #header>
            <div class="chart-header">
              <span class="card-title">Token 消耗趋势（近30天）</span>
              <span class="card-subtitle">tokens</span>
            </div>
          </template>
          <v-chart :option="tokenConsumptionChartOption" class="perf-chart" autoresize />
        </el-card>
      </el-col>
    </el-row>

    <!-- 错误率统计 + DAU 趋势图 -->
    <el-row :gutter="16" class="stats-row">
      <el-col :xs="24" :sm="6">
        <el-card shadow="hover" class="sub-card error-card">
          <template #header><span class="card-title">错误率统计</span></template>
          <div class="error-ring-wrap">
            <v-chart :option="errorRateChartOption" class="error-chart" autoresize />
          </div>
          <div class="error-detail">
            <div class="error-row">
              <span class="error-dot success"></span>
              <span>成功 {{ performance.error_rate?.success_count || 0 }}</span>
            </div>
            <div class="error-row">
              <span class="error-dot failed"></span>
              <span>失败 {{ performance.error_rate?.failed_count || 0 }}</span>
            </div>
            <div class="error-row">
              <span class="error-dot today"></span>
              <span>今日失败 {{ performance.error_rate?.today_failed || 0 }}</span>
            </div>
          </div>
        </el-card>
      </el-col>
      <el-col :xs="24" :sm="18">
        <el-card shadow="hover" class="chart-card">
          <template #header>
            <div class="chart-header">
              <span class="card-title">日活跃用户趋势（近30天）</span>
              <span class="card-subtitle">DAU</span>
            </div>
          </template>
          <v-chart :option="dauChartOption" class="dau-chart" autoresize />
        </el-card>
      </el-col>
    </el-row>

    <!-- 工具调用统计 + WAU -->
    <el-row :gutter="16" class="stats-row">
      <el-col :xs="24" :sm="12">
        <el-card shadow="hover" class="sub-card">
          <template #header><span class="card-title">工具调用</span></template>
          <div class="today-grid">
            <div class="today-item">
              <span class="today-value">{{ dashboard.tool_stats?.total_calls || 0 }}</span>
              <span class="today-label">总调用次数</span>
            </div>
          </div>
          <div v-if="dashboard.tool_stats?.top_tools?.length" style="margin-top: 8px">
            <div v-for="t in dashboard.tool_stats.top_tools" :key="t.name" class="tool-rank">
              <span class="tool-name">{{ t.name }}</span>
              <span class="tool-count">{{ t.count }} 次</span>
            </div>
          </div>
        </el-card>
      </el-col>
      <el-col :xs="24" :sm="12">
        <el-card shadow="hover" class="sub-card">
          <template #header><span class="card-title">周活跃用户趋势（近12周）</span></template>
          <div class="wau-list">
            <div v-for="(w, i) in activity.wau" :key="i" class="wau-item">
              <span class="wau-label">{{ formatWeek(w.week) }}</span>
              <div class="wau-bar-bg">
                <div class="wau-bar" :style="{ width: wauBarWidth(w.count) }"></div>
              </div>
              <span class="wau-count">{{ w.count }}</span>
            </div>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <!-- 功能3：对话质量分析 + 功能5：知识库查询趋势 -->
    <el-row :gutter="16" class="stats-row">
      <el-col :xs="24" :sm="12">
        <el-card shadow="hover" class="chart-card">
          <template #header>
            <div class="chart-header">
              <span class="card-title">对话质量分析（近30天）</span>
              <span class="card-subtitle">平均对话轮次</span>
            </div>
          </template>
          <v-chart :option="conversationQualityChartOption" class="perf-chart" autoresize />
        </el-card>
      </el-col>
      <el-col :xs="24" :sm="12">
        <el-card shadow="hover" class="chart-card">
          <template #header>
            <div class="chart-header">
              <span class="card-title">知识库查询趋势（近30天）</span>
              <span class="card-subtitle">查询量</span>
            </div>
          </template>
          <v-chart :option="knowledgeQueryChartOption" class="perf-chart" autoresize />
        </el-card>
      </el-col>
    </el-row>

    <!-- 功能4：工具调用分析 + 功能6：财务数据概览 -->
    <el-row :gutter="16" class="stats-row">
      <el-col :xs="24" :sm="14">
        <el-card shadow="hover" class="sub-card">
          <template #header><span class="card-title">工具调用分析</span></template>
          <el-table :data="toolAnalysisData" size="small" style="width: 100%" stripe>
            <el-table-column prop="name" label="工具名称" min-width="120" />
            <el-table-column prop="total_calls" label="调用次数" width="90" align="center" />
            <el-table-column prop="success_rate" label="成功率" width="90" align="center">
              <template #default="{ row }">
                <span :style="{ color: row.success_rate >= 90 ? '#788C5D' : row.success_rate >= 50 ? '#C9A961' : '#C0392B' }">
                  {{ row.success_rate }}%
                </span>
              </template>
            </el-table-column>
            <el-table-column prop="avg_duration_ms" label="平均耗时(ms)" width="110" align="center" />
          </el-table>
          <div v-if="toolAnalysisData.length === 0" class="empty-state" style="padding: 20px">暂无工具调用数据</div>
        </el-card>
      </el-col>
      <el-col :xs="24" :sm="10">
        <el-card shadow="hover" class="sub-card">
          <template #header><span class="card-title">财务数据概览</span></template>
          <div class="fin-grid">
            <div class="fin-item">
              <span class="fin-value">{{ insights.financial_overview?.total_captures || 0 }}</span>
              <span class="fin-label">总采集次数</span>
            </div>
            <div class="fin-item">
              <span class="fin-value pending">{{ insights.financial_overview?.pending_count || 0 }}</span>
              <span class="fin-label">待处理</span>
            </div>
            <div class="fin-item">
              <span class="fin-value date">{{ fmtDate(insights.financial_overview?.latest_update) }}</span>
              <span class="fin-label">最近更新</span>
            </div>
          </div>
          <div class="fin-summary" v-if="insights.conversation_quality">
            <div class="fin-stat">
              <span class="fin-stat-label">平均对话轮次</span>
              <span class="fin-stat-value">{{ insights.conversation_quality?.overall_avg_turns || 0 }}</span>
            </div>
            <div class="fin-stat">
              <span class="fin-stat-label">总会话数</span>
              <span class="fin-stat-value">{{ insights.conversation_quality?.total_sessions || 0 }}</span>
            </div>
            <div class="fin-stat">
              <span class="fin-stat-label">总消息数</span>
              <span class="fin-stat-value">{{ insights.conversation_quality?.total_messages || 0 }}</span>
            </div>
            <div class="fin-stat">
              <span class="fin-stat-label">知识库命中率</span>
              <span class="fin-stat-value">{{ insights.knowledge_stats?.hit_rate || 0 }}%</span>
            </div>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <!-- 近期活动 -->
    <el-card shadow="hover" class="activity-card">
      <template #header><span class="card-title">近期活动</span></template>
      <div v-if="dashboard.recent_activity?.length" class="activity-list">
        <div v-for="(a, i) in dashboard.recent_activity" :key="i" class="activity-item">
          <el-tag :type="a.type === 'chat' ? 'info' : 'warning'" size="small" effect="plain">
            {{ a.type === 'chat' ? '对话' : '上传' }}
          </el-tag>
          <span class="activity-content">{{ a.content }}</span>
          <span class="activity-time">{{ fmtTime(a.time) }}</span>
        </div>
      </div>
      <div v-else class="empty-state">暂无活动数据</div>
    </el-card>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { LineChart, BarChart, PieChart } from 'echarts/charts'
import { GridComponent, TooltipComponent, LegendComponent } from 'echarts/components'
import VChart from 'vue-echarts'
import { DataBoard, ChatDotSquare, Collection, Files } from '@element-plus/icons-vue'
import { getDashboardStats, getUserActivity, getAgentPerformance, getConversationInsights } from '../../api/admin.js'

// 注册 ECharts 组件
use([CanvasRenderer, LineChart, BarChart, PieChart, GridComponent, TooltipComponent, LegendComponent])

const dashboard = ref({})
const activity = ref({ dau: [], wau: [], total_active_users: 0, today_active_users: 0 })
const performance = ref({ daily_response_time: [], daily_token_consumption: [], error_rate: {} })
const insights = ref({})

const statCards = computed(() => [
  { key: 'users', value: dashboard.value.user_count || 0, label: '总用户数', icon: DataBoard, color: '#C9A961' },
  { key: 'requests', value: dashboard.value.total_requests || 0, label: '总请求数', icon: ChatDotSquare, color: '#7EC8E3' },
  { key: 'tokens', value: formatTokens(dashboard.value.total_tokens || 0), label: '总 Token 消耗', icon: Collection, color: '#788C5D' },
  { key: 'avg', value: (dashboard.value.avg_response_ms || 0) + 'ms', label: '平均响应时间', icon: Files, color: '#8B8378' },
])

// 本周活跃用户数
const wauTrend = computed(() => {
  const wau = activity.value.wau || []
  return wau.length > 0 ? wau[wau.length - 1].count : 0
})

// DAU 图表配置
const dauChartOption = computed(() => {
  const dau = activity.value.dau || []
  return {
    tooltip: {
      trigger: 'axis',
      backgroundColor: 'rgba(255,255,255,0.95)',
      borderColor: '#E8E8E8',
      borderWidth: 1,
      textStyle: { color: '#303133', fontSize: 12 },
      formatter: params => {
        const p = params[0]
        return `<strong>${p.axisValue}</strong><br/>活跃用户: ${p.value} 人`
      },
    },
    grid: { left: 50, right: 20, top: 20, bottom: 30 },
    xAxis: {
      type: 'category',
      data: dau.map(d => d.date.slice(5)),
      axisLabel: { fontSize: 11, color: '#909399', interval: 4 },
      axisLine: { lineStyle: { color: '#ECEEF1' } },
      axisTick: { show: false },
    },
    yAxis: {
      type: 'value',
      minInterval: 1,
      axisLabel: { fontSize: 11, color: '#909399' },
      splitLine: { lineStyle: { color: '#F0F1F4', type: 'dashed' } },
    },
    series: [{
      type: 'line',
      data: dau.map(d => d.count),
      smooth: true,
      symbol: 'circle',
      symbolSize: 6,
      lineStyle: { color: '#C9A961', width: 2 },
      itemStyle: { color: '#C9A961' },
      areaStyle: {
        color: {
          type: 'linear',
          x: 0, y: 0, x2: 0, y2: 1,
          colorStops: [
            { offset: 0, color: 'rgba(201,169,97,0.3)' },
            { offset: 1, color: 'rgba(201,169,97,0.02)' },
          ],
        },
      },
    }],
  }
})

// 响应时间趋势图
const responseTimeChartOption = computed(() => {
  const data = performance.value.daily_response_time || []
  return {
    tooltip: {
      trigger: 'axis',
      backgroundColor: 'rgba(255,255,255,0.95)',
      borderColor: '#E8E8E8',
      borderWidth: 1,
      textStyle: { color: '#303133', fontSize: 12 },
      formatter: params => {
        const p = params[0]
        return `<strong>${p.axisValue}</strong><br/>平均响应: ${p.value} ms`
      },
    },
    grid: { left: 50, right: 20, top: 20, bottom: 30 },
    xAxis: {
      type: 'category',
      data: data.map(d => d.date.slice(5)),
      axisLabel: { fontSize: 11, color: '#909399', interval: 4 },
      axisLine: { lineStyle: { color: '#ECEEF1' } },
      axisTick: { show: false },
    },
    yAxis: {
      type: 'value',
      axisLabel: { fontSize: 11, color: '#909399', formatter: '{value} ms' },
      splitLine: { lineStyle: { color: '#F0F1F4', type: 'dashed' } },
    },
    series: [{
      type: 'line',
      data: data.map(d => d.avg_response_ms),
      smooth: true,
      symbol: 'diamond',
      symbolSize: 6,
      lineStyle: { color: '#7EC8E3', width: 2 },
      itemStyle: { color: '#7EC8E3' },
      areaStyle: {
        color: {
          type: 'linear', x: 0, y: 0, x2: 0, y2: 1,
          colorStops: [
            { offset: 0, color: 'rgba(126,200,227,0.3)' },
            { offset: 1, color: 'rgba(126,200,227,0.02)' },
          ],
        },
      },
    }],
  }
})

// Token 消耗趋势图
const tokenConsumptionChartOption = computed(() => {
  const data = performance.value.daily_token_consumption || []
  return {
    tooltip: {
      trigger: 'axis',
      backgroundColor: 'rgba(255,255,255,0.95)',
      borderColor: '#E8E8E8',
      borderWidth: 1,
      textStyle: { color: '#303133', fontSize: 12 },
      formatter: params => {
        const p = params[0]
        return `<strong>${p.axisValue}</strong><br/>消耗: ${p.value} tokens`
      },
    },
    grid: { left: 55, right: 20, top: 20, bottom: 30 },
    xAxis: {
      type: 'category',
      data: data.map(d => d.date.slice(5)),
      axisLabel: { fontSize: 11, color: '#909399', interval: 4 },
      axisLine: { lineStyle: { color: '#ECEEF1' } },
      axisTick: { show: false },
    },
    yAxis: {
      type: 'value',
      axisLabel: { fontSize: 11, color: '#909399' },
      splitLine: { lineStyle: { color: '#F0F1F4', type: 'dashed' } },
    },
    series: [{
      type: 'bar',
      data: data.map(d => d.tokens),
      barWidth: '60%',
      itemStyle: {
        color: {
          type: 'linear', x: 0, y: 0, x2: 0, y2: 1,
          colorStops: [
            { offset: 0, color: '#788C5D' },
            { offset: 1, color: '#A0B87A' },
          ],
        },
        borderRadius: [3, 3, 0, 0],
      },
    }],
  }
})

// 错误率环形图
const errorRateChartOption = computed(() => {
  const err = performance.value.error_rate || {}
  const total = (err.success_count || 0) + (err.failed_count || 0)
  if (total === 0) {
    return {
      series: [{
        type: 'pie',
        radius: ['60%', '80%'],
        center: ['50%', '50%'],
        data: [{ value: 1, name: '暂无数据', itemStyle: { color: '#F0F1F4' } }],
        label: { show: false },
        emphasis: { scale: false },
      }],
    }
  }
  return {
    tooltip: { trigger: 'item', formatter: '{b}: {c} ({d}%)' },
    series: [{
      type: 'pie',
      radius: ['60%', '80%'],
      center: ['50%', '50%'],
      avoidLabelOverlap: false,
      label: {
        show: true,
        position: 'center',
        formatter: () => `${err.success_rate || 0}%`,
        fontSize: 22,
        fontWeight: 700,
        color: '#303133',
      },
      emphasis: {
        label: { show: true, fontSize: 24, fontWeight: 'bold' },
      },
      data: [
        { value: err.success_count || 0, name: '成功', itemStyle: { color: '#788C5D' } },
        { value: err.failed_count || 0, name: '失败', itemStyle: { color: '#C0392B' } },
      ],
    }],
  }
})

// 对话质量分析 - 平均对话轮次趋势
const conversationQualityChartOption = computed(() => {
  const data = insights.value.conversation_quality?.daily_turns || []
  return {
    tooltip: {
      trigger: 'axis',
      backgroundColor: 'rgba(255,255,255,0.95)',
      borderColor: '#E8E8E8',
      borderWidth: 1,
      textStyle: { color: '#303133', fontSize: 12 },
      formatter: params => {
        const p = params[0]
        const item = data.find(d => d.date.slice(5) === p.axisValue)
        return `<strong>${p.axisValue}</strong><br/>平均轮次: ${p.value}<br/>会话数: ${item?.sessions || 0}`
      },
    },
    grid: { left: 50, right: 20, top: 20, bottom: 30 },
    xAxis: {
      type: 'category',
      data: data.map(d => d.date.slice(5)),
      axisLabel: { fontSize: 11, color: '#909399', interval: 4 },
      axisLine: { lineStyle: { color: '#ECEEF1' } },
      axisTick: { show: false },
    },
    yAxis: {
      type: 'value',
      axisLabel: { fontSize: 11, color: '#909399' },
      splitLine: { lineStyle: { color: '#F0F1F4', type: 'dashed' } },
    },
    series: [{
      type: 'line',
      data: data.map(d => d.avg_turns),
      smooth: true,
      symbol: 'diamond',
      symbolSize: 6,
      lineStyle: { color: '#8B8378', width: 2 },
      itemStyle: { color: '#8B8378' },
      areaStyle: {
        color: {
          type: 'linear', x: 0, y: 0, x2: 0, y2: 1,
          colorStops: [
            { offset: 0, color: 'rgba(139,131,120,0.3)' },
            { offset: 1, color: 'rgba(139,131,120,0.02)' },
          ],
        },
      },
    }],
  }
})

// 知识库查询趋势图
const knowledgeQueryChartOption = computed(() => {
  const data = insights.value.knowledge_stats?.daily_queries || []
  return {
    tooltip: {
      trigger: 'axis',
      backgroundColor: 'rgba(255,255,255,0.95)',
      borderColor: '#E8E8E8',
      borderWidth: 1,
      textStyle: { color: '#303133', fontSize: 12 },
      formatter: params => {
        const p = params[0]
        return `<strong>${p.axisValue}</strong><br/>查询: ${p.value} 次`
      },
    },
    grid: { left: 50, right: 20, top: 20, bottom: 30 },
    xAxis: {
      type: 'category',
      data: data.map(d => d.date.slice(5)),
      axisLabel: { fontSize: 11, color: '#909399', interval: 4 },
      axisLine: { lineStyle: { color: '#ECEEF1' } },
      axisTick: { show: false },
    },
    yAxis: {
      type: 'value',
      minInterval: 1,
      axisLabel: { fontSize: 11, color: '#909399' },
      splitLine: { lineStyle: { color: '#F0F1F4', type: 'dashed' } },
    },
    series: [{
      type: 'bar',
      data: data.map(d => d.queries),
      barWidth: '60%',
      itemStyle: {
        color: {
          type: 'linear', x: 0, y: 0, x2: 0, y2: 1,
          colorStops: [
            { offset: 0, color: '#7EC8E3' },
            { offset: 1, color: '#A8DAEE' },
          ],
        },
        borderRadius: [3, 3, 0, 0],
      },
    }],
  }
})

// 工具调用分析表格数据
const toolAnalysisData = computed(() => {
  return insights.value.tool_analysis || []
})

// WAU 柱状图宽度
const maxWauCount = computed(() => {
  const counts = (activity.value.wau || []).map(w => w.count)
  return Math.max(...counts, 1)
})

function wauBarWidth(count) {
  const pct = (count / maxWauCount.value) * 100
  return Math.max(pct, 2) + '%'
}

function formatWeek(weekStr) {
  if (!weekStr) return ''
  const d = new Date(weekStr)
  const m = d.getMonth() + 1
  const day = d.getDate()
  return `${m}/${day}`
}

function formatTokens(n) {
  if (!n) return '0'
  if (n >= 1000000) return (n / 1000000).toFixed(1) + 'M'
  if (n >= 1000) return (n / 1000).toFixed(1) + 'K'
  return String(n)
}

function fmtTime(t) {
  if (!t) return ''
  return new Date(t).toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
}

function fmtDate(t) {
  if (!t) return '暂无'
  const d = new Date(t)
  return `${d.getMonth() + 1}/${d.getDate()} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

onMounted(async () => {
  try {
    const [dashRes, actRes, perfRes, insightRes] = await Promise.all([
      getDashboardStats(),
      getUserActivity(),
      getAgentPerformance(),
      getConversationInsights(),
    ])
    dashboard.value = dashRes?.data?.data || dashRes?.data || {}
    const actData = actRes?.data?.data || actRes?.data || {}
    activity.value = {
      dau: actData.dau || [],
      wau: actData.wau || [],
      total_active_users: actData.total_active_users || 0,
      today_active_users: actData.today_active_users || 0,
    }
    const perfData = perfRes?.data?.data || perfRes?.data || {}
    performance.value = {
      daily_response_time: perfData.daily_response_time || [],
      daily_token_consumption: perfData.daily_token_consumption || [],
      error_rate: perfData.error_rate || {},
    }
    const insightData = insightRes?.data?.data || insightRes?.data || {}
    insights.value = insightData
  } catch (e) {
    console.warn('Dashboard load failed:', e)
  }
})
</script>

<style scoped>
.admin-dashboard { width: 100%; }
.page-title { font-size: 20px; font-weight: 700; color: #1A1D2E; margin-bottom: 20px; }
.stats-row { margin-bottom: 16px; }
.stat-card { border-radius: 8px; }
.stat-body { display: flex; align-items: center; gap: 14px; }
.stat-icon { width: 44px; height: 44px; border-radius: 10px; display: flex; align-items: center; justify-content: center; color: #fff; flex-shrink: 0; }
.stat-info { flex: 1; min-width: 0; }
.stat-value { font-size: 22px; font-weight: 700; color: #303133; line-height: 1.2; }
.stat-label { font-size: 12px; color: #909399; margin-top: 2px; }
.sub-card { border-radius: 8px; height: 100%; }
.card-title { font-weight: 600; color: #303133; font-size: 14px; }
.card-subtitle { font-size: 11px; color: #909399; font-weight: 400; }
.chart-header { display: flex; align-items: center; gap: 8px; }
.today-grid { display: flex; gap: 16px; }
.today-item { flex: 1; text-align: center; }
.today-value { font-size: 20px; font-weight: 700; color: #C9A961; display: block; }
.today-label { font-size: 12px; color: #909399; margin-top: 4px; }
.tool-rank { display: flex; justify-content: space-between; padding: 4px 0; font-size: 13px; }
.tool-name { color: #303133; }
.tool-count { color: #909399; }
.chart-card { border-radius: 8px; margin-bottom: 16px; }
.dau-chart { height: 260px; width: 100%; }
.perf-chart { height: 220px; width: 100%; }
.error-card { display: flex; flex-direction: column; }
.error-ring-wrap { display: flex; justify-content: center; }
.error-chart { height: 140px; width: 140px; }
.error-detail { margin-top: 8px; display: flex; flex-direction: column; gap: 6px; }
.error-row { display: flex; align-items: center; gap: 8px; font-size: 13px; color: #606266; }
.error-dot { width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; }
.error-dot.success { background: #788C5D; }
.error-dot.failed { background: #C0392B; }
.error-dot.today { background: #C9A961; }
.wau-list { display: flex; flex-direction: column; gap: 6px; }
.wau-item { display: flex; align-items: center; gap: 8px; font-size: 13px; }
.wau-label { width: 44px; color: #606266; flex-shrink: 0; }
.wau-bar-bg { flex: 1; height: 16px; background: #F0F1F4; border-radius: 8px; overflow: hidden; }
.wau-bar { height: 100%; background: linear-gradient(90deg, #C9A961, #E8D5A3); border-radius: 8px; transition: width 0.6s ease; min-width: 4px; }
.wau-count { width: 30px; text-align: right; color: #303133; font-weight: 600; }
.activity-card { border-radius: 8px; }
.activity-list { display: flex; flex-direction: column; gap: 8px; }
.activity-item { display: flex; align-items: center; gap: 10px; padding: 8px 0; border-bottom: 1px solid #f0f0f0; }
.activity-item:last-child { border-bottom: none; }
.activity-content { flex: 1; font-size: 13px; color: #303133; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.activity-time { font-size: 12px; color: #909399; white-space: nowrap; }
.empty-state { text-align: center; padding: 24px; color: #909399; font-size: 14px; }

/* 财务概览 */
.fin-grid { display: flex; gap: 12px; margin-bottom: 16px; }
.fin-item { flex: 1; text-align: center; background: #F8F9FA; border-radius: 8px; padding: 12px 4px; }
.fin-value { font-size: 20px; font-weight: 700; color: #1B3A4B; display: block; }
.fin-value.pending { color: #C0392B; }
.fin-value.date { font-size: 14px; }
.fin-label { font-size: 12px; color: #909399; margin-top: 4px; display: block; }
.fin-summary { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.fin-stat { background: #F8F9FA; border-radius: 6px; padding: 8px; text-align: center; }
.fin-stat-label { font-size: 11px; color: #909399; display: block; }
.fin-stat-value { font-size: 16px; font-weight: 600; color: #303133; display: block; margin-top: 2px; }
</style>