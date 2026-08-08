<template>
  <div class="dashboard">
    <!-- 统计卡片（第一行：核心指标） -->
    <el-row :gutter="20" class="stat-row">
      <el-col :xs="24" :sm="12" :lg="6">
        <el-card shadow="hover" class="stat-card">
          <div class="stat-content">
            <div class="stat-icon" style="background: #e6f7ff; color: #1890ff">
              <el-icon :size="28"><UserFilled /></el-icon>
            </div>
            <div class="stat-info">
              <div class="stat-label">用户数量</div>
              <div class="stat-value">{{ stats.user_count ?? '--' }}</div>
            </div>
          </div>
        </el-card>
      </el-col>

      <el-col :xs="24" :sm="12" :lg="6">
        <el-card shadow="hover" class="stat-card">
          <div class="stat-content">
            <div class="stat-icon" style="background: #f6ffed; color: #52c41a">
              <el-icon :size="28"><Connection /></el-icon>
            </div>
            <div class="stat-info">
              <div class="stat-label">请求总量</div>
              <div class="stat-value">{{ stats.total_requests ?? '--' }}</div>
            </div>
          </div>
        </el-card>
      </el-col>

      <el-col :xs="24" :sm="12" :lg="6">
        <el-card shadow="hover" class="stat-card">
          <div class="stat-content">
            <div class="stat-icon" style="background: #fff7e6; color: #fa8c16">
              <el-icon :size="28"><Coin /></el-icon>
            </div>
            <div class="stat-info">
              <div class="stat-label">Token 消耗</div>
              <div class="stat-value">{{ formatNumber(stats.total_tokens) }}</div>
            </div>
          </div>
        </el-card>
      </el-col>

      <el-col :xs="24" :sm="12" :lg="6">
        <el-card shadow="hover" class="stat-card">
          <div class="stat-content">
            <div class="stat-icon" style="background: #f9f0ff; color: #722ed1">
              <el-icon :size="28"><Timer /></el-icon>
            </div>
            <div class="stat-info">
              <div class="stat-label">平均响应时间</div>
              <div class="stat-value">{{ stats.avg_response_ms ? stats.avg_response_ms + ' ms' : '--' }}</div>
            </div>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <!-- 统计卡片（第二行：今日+知识库+工具） -->
    <el-row :gutter="20" class="stat-row">
      <el-col :xs="24" :sm="8" :lg="8">
        <el-card shadow="hover" class="stat-card">
          <div class="stat-content">
            <div class="stat-icon" style="background: #e6fffb; color: #13c2c2">
              <el-icon :size="28"><ChatDotRound /></el-icon>
            </div>
            <div class="stat-info">
              <div class="stat-label">今日对话 / Token</div>
              <div class="stat-value">{{ todayStats.conversations }} <span class="stat-sub">/ {{ formatNumber(todayStats.tokens) }}</span></div>
            </div>
          </div>
        </el-card>
      </el-col>

      <el-col :xs="24" :sm="8" :lg="8">
        <el-card shadow="hover" class="stat-card">
          <div class="stat-content">
            <div class="stat-icon" style="background: #f0f5ff; color: #2f54eb">
              <el-icon :size="28"><FolderOpened /></el-icon>
            </div>
            <div class="stat-info">
              <div class="stat-label">知识库文档 / 块</div>
              <div class="stat-value">{{ knowledgeStats.document_count }} <span class="stat-sub">/ {{ knowledgeStats.chunk_count }}</span></div>
            </div>
          </div>
        </el-card>
      </el-col>

      <el-col :xs="24" :sm="8" :lg="8">
        <el-card shadow="hover" class="stat-card">
          <div class="stat-content">
            <div class="stat-icon" style="background: #fff0f6; color: #eb2f96">
              <el-icon :size="28"><Tools /></el-icon>
            </div>
            <div class="stat-info">
              <div class="stat-label">工具调用次数</div>
              <div class="stat-value">{{ toolStats.total_calls ?? '--' }}</div>
            </div>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <!-- 图表 -->
    <el-row :gutter="20" class="chart-row">
      <el-col :xs="24" :lg="12">
        <el-card shadow="hover">
          <template #header>
            <span class="card-title">请求趋势（近7天）</span>
          </template>
          <v-chart :option="requestChartOption" style="height: 300px" autoresize />
        </el-card>
      </el-col>

      <el-col :xs="24" :lg="12">
        <el-card shadow="hover">
          <template #header>
            <span class="card-title">Token 消耗趋势（近7天）</span>
          </template>
          <v-chart :option="tokenChartOption" style="height: 300px" autoresize />
        </el-card>
      </el-col>
    </el-row>

    <!-- 最近请求 + 工具排行 -->
    <el-row :gutter="20" class="chart-row">
      <el-col :xs="24" :lg="16">
        <el-card shadow="hover" class="recent-card">
          <template #header>
            <span class="card-title">最近请求</span>
          </template>
          <el-table :data="recentTraces" stripe size="small" v-loading="loading">
            <el-table-column prop="id" label="ID" width="60" />
            <el-table-column prop="query" label="问题" show-overflow-tooltip />
            <el-table-column prop="mode" label="模式" width="100" />
            <el-table-column prop="status" label="状态" width="90">
              <template #default="{ row }">
                <el-tag :type="statusType(row.status)" size="small">{{ row.status }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="total_tokens" label="Tokens" width="80" />
            <el-table-column prop="created_at" label="时间" width="160">
              <template #default="{ row }">{{ fmtDate(row.created_at) }}</template>
            </el-table-column>
          </el-table>
        </el-card>
      </el-col>

      <el-col :xs="24" :lg="8">
        <el-card shadow="hover" class="recent-card">
          <template #header>
            <span class="card-title">最常用工具</span>
          </template>
          <div v-if="toolStats.top_tools?.length" class="tool-rank-list">
            <div v-for="(t, i) in toolStats.top_tools" :key="i" class="tool-rank-item">
              <span class="tool-rank-num">{{ i + 1 }}</span>
              <span class="tool-rank-name">{{ t.name }}</span>
              <span class="tool-rank-count">{{ t.count }} 次</span>
            </div>
          </div>
          <el-empty v-else description="暂无工具调用数据" :image-size="60" />
        </el-card>
      </el-col>
    </el-row>

    <!-- 近期活动 -->
    <el-card shadow="hover" class="recent-card">
      <template #header>
        <span class="card-title">近期活动</span>
      </template>
      <div v-if="recentActivity.length" class="activity-list">
        <div v-for="(item, i) in recentActivity" :key="i" class="activity-item">
          <span class="activity-dot" :class="item.type" />
          <span class="activity-type">{{ item.type === 'chat' ? '💬' : '📄' }}</span>
          <span class="activity-content">{{ item.content }}</span>
          <span class="activity-time">{{ fmtDate(item.time) }}</span>
        </div>
      </div>
      <el-empty v-else description="暂无活动记录" :image-size="60" />
    </el-card>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import VChart from 'vue-echarts'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { LineChart, BarChart } from 'echarts/charts'
import { GridComponent, TooltipComponent, LegendComponent } from 'echarts/components'
import { UserFilled, Connection, Coin, Timer, ChatDotRound, FolderOpened, Tools } from '@element-plus/icons-vue'
import { getDashboardStats, getAllTraces, getUserTraces } from '../api/admin'

use([CanvasRenderer, LineChart, BarChart, GridComponent, TooltipComponent, LegendComponent])

const loading = ref(false)
const stats = reactive({
  user_count: 0,
  total_requests: 0,
  total_tokens: 0,
  avg_response_ms: 0,
})

const todayStats = reactive({ conversations: 0, tokens: 0 })
const knowledgeStats = reactive({ document_count: 0, chunk_count: 0 })
const toolStats = reactive({ total_calls: 0, top_tools: [] })
const recentActivity = ref([])

const recentTraces = ref([])
const dailyStats = ref([])

function formatNumber(n) {
  if (n == null) return '--'
  if (n >= 1000000) return (n / 1000000).toFixed(1) + 'M'
  if (n >= 1000) return (n / 1000).toFixed(1) + 'K'
  return String(n)
}

function statusType(s) {
  return s === 'success' ? 'success' : s === 'failed' ? 'danger' : 'info'
}

function fmtDate(d) {
  if (!d) return '--'
  return new Date(d).toLocaleString('zh-CN')
}

const requestChartOption = computed(() => ({
  tooltip: { trigger: 'axis' },
  grid: { left: '3%', right: '4%', bottom: '3%', containLabel: true },
  xAxis: {
    type: 'category',
    data: dailyStats.value.map(d => d.date),
  },
  yAxis: { type: 'value', minInterval: 1 },
  series: [{
    name: '请求量',
    type: 'bar',
    data: dailyStats.value.map(d => d.requests),
    itemStyle: { color: '#409EFF', borderRadius: [4, 4, 0, 0] },
  }],
}))

const tokenChartOption = computed(() => ({
  tooltip: { trigger: 'axis' },
  grid: { left: '3%', right: '4%', bottom: '3%', containLabel: true },
  xAxis: {
    type: 'category',
    data: dailyStats.value.map(d => d.date),
  },
  yAxis: { type: 'value' },
  series: [{
    name: 'Token 消耗',
    type: 'line',
    smooth: true,
    data: dailyStats.value.map(d => d.tokens),
    itemStyle: { color: '#52c41a' },
    areaStyle: {
      color: {
        type: 'linear', x: 0, y: 0, x2: 0, y2: 1,
        colorStops: [
          { offset: 0, color: 'rgba(82, 196, 26, 0.3)' },
          { offset: 1, color: 'rgba(82, 196, 26, 0.05)' },
        ],
      },
    },
  }],
}))

onMounted(async () => {
  loading.value = true
  try {
    // Dashboard stats（需要 admin 权限；非 admin 用户静默跳过）
    try {
      const { data: dashData } = await getDashboardStats()
      if (dashData?.code === 200) {
        const d = dashData.data
        stats.user_count = d.user_count ?? 0
        stats.total_requests = d.total_requests ?? 0
        stats.total_tokens = d.total_tokens ?? 0
        stats.avg_response_ms = d.avg_response_ms ?? 0
        dailyStats.value = d.daily_stats ?? []
        Object.assign(todayStats, d.today_stats || { conversations: 0, tokens: 0 })
        Object.assign(knowledgeStats, d.knowledge_stats || { document_count: 0, chunk_count: 0 })
        Object.assign(toolStats, d.tool_stats || { total_calls: 0, top_tools: [] })
        recentActivity.value = d.recent_activity || []
      }
    } catch (e) {
      // 非 admin 用户无法访问管理后台，使用个人数据
      console.log('Admin dashboard unavailable, using user data:', e.response?.status)
    }

    // Recent traces（使用用户级接口，所有登录用户可用）
    try {
      const { data: traceData } = await getUserTraces({ limit: 10 })
      if (traceData?.code === 200) {
        recentTraces.value = traceData.data?.traces ?? []
      }
    } catch (e) {
      console.warn('User traces fetch failed:', e.message)
    }
  } catch (e) {
    console.warn('Dashboard data fetch failed:', e.message)
    ElMessage.warning('数据加载失败，请检查后端服务是否运行')
  } finally {
    loading.value = false
  }
})
</script>

<style scoped>
.dashboard {
  max-width: 1400px;
}

.stat-row {
  margin-bottom: 20px;
}

.stat-card {
  cursor: default;
}

.stat-content {
  display: flex;
  align-items: center;
  gap: 16px;
}

.stat-icon {
  width: 56px;
  height: 56px;
  border-radius: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.stat-label {
  font-size: 13px;
  color: #909399;
  margin-bottom: 4px;
}

.stat-value {
  font-size: 24px;
  font-weight: 700;
  color: #303133;
}

.chart-row {
  margin-bottom: 20px;
}

.card-title {
  font-weight: 600;
  color: #303133;
}

.recent-card {
  max-width: 100%;
}

.stat-sub {
  font-size: 14px;
  font-weight: 400;
  color: #909399;
}

/* 工具排行 */
.tool-rank-list {
  padding: 4px 0;
}
.tool-rank-item {
  display: flex;
  align-items: center;
  padding: 8px 0;
  border-bottom: 1px solid #f0f0f0;
}
.tool-rank-item:last-child {
  border-bottom: none;
}
.tool-rank-num {
  width: 24px;
  height: 24px;
  border-radius: 6px;
  background: #f0f5ff;
  color: #2f54eb;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  font-weight: 700;
  margin-right: 10px;
  flex-shrink: 0;
}
.tool-rank-item:first-child .tool-rank-num {
  background: #2f54eb;
  color: #fff;
}
.tool-rank-name {
  flex: 1;
  font-size: 13px;
  font-family: monospace;
  color: #303133;
}
.tool-rank-count {
  font-size: 12px;
  color: #909399;
}

/* 近期活动 */
.activity-list {
  padding: 4px 0;
}
.activity-item {
  display: flex;
  align-items: center;
  padding: 8px 0;
  border-bottom: 1px solid #f0f0f0;
  gap: 8px;
}
.activity-item:last-child {
  border-bottom: none;
}
.activity-type {
  flex-shrink: 0;
  font-size: 14px;
}
.activity-content {
  flex: 1;
  font-size: 13px;
  color: #303133;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.activity-time {
  flex-shrink: 0;
  font-size: 12px;
  color: #909399;
}
</style>
