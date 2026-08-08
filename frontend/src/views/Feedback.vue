<template>
  <div class="feedback-page">
    <!-- 统计卡片 -->
    <el-row :gutter="20" class="stat-row">
      <el-col :xs="24" :sm="8">
        <el-card shadow="hover" class="stat-card">
          <div class="stat-content">
            <div class="stat-icon" style="background: #e6f7ff; color: #1890ff">
              <el-icon :size="28"><StarFilled /></el-icon>
            </div>
            <div class="stat-info">
              <div class="stat-label">平均评分</div>
              <div class="stat-value">{{ stats.avg_rating ?? '--' }}</div>
            </div>
          </div>
        </el-card>
      </el-col>

      <el-col :xs="24" :sm="8">
        <el-card shadow="hover" class="stat-card">
          <div class="stat-content">
            <div class="stat-icon" style="background: #fff7e6; color: #fa8c16">
              <el-icon :size="28"><WarningFilled /></el-icon>
            </div>
            <div class="stat-info">
              <div class="stat-label">Bad Cases</div>
              <div class="stat-value">{{ stats.bad_case_count ?? '--' }}</div>
            </div>
          </div>
        </el-card>
      </el-col>

      <el-col :xs="24" :sm="8">
        <el-card shadow="hover" class="stat-card">
          <div class="stat-content">
            <div class="stat-icon" style="background: #f6ffed; color: #52c41a">
              <el-icon :size="28"><ChatLineSquare /></el-icon>
            </div>
            <div class="stat-info">
              <div class="stat-label">反馈总数</div>
              <div class="stat-value">{{ stats.total_feedback ?? '--' }}</div>
            </div>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <!-- 评分分布图 -->
    <el-row :gutter="20" class="chart-row">
      <el-col :xs="24" :lg="12">
        <el-card shadow="hover">
          <template #header>
            <span class="card-title">用户评分分布</span>
          </template>
          <v-chart :option="ratingChartOption" style="height: 280px" autoresize />
        </el-card>
      </el-col>

      <el-col :xs="24" :lg="12">
        <el-card shadow="hover">
          <template #header>
            <div class="card-header">
              <span class="card-title">Bad Cases 列表</span>
              <el-button size="small" type="primary" :loading="analyzing" @click="doAnalyze">
                分析反馈
              </el-button>
            </div>
          </template>
          <el-table :data="badCases" stripe size="small" max-height="280" v-loading="loading">
            <el-table-column prop="trace_id" label="Trace ID" width="80" />
            <el-table-column prop="user_rating" label="用户评分" width="90" align="center">
              <template #default="{ row }">
                <el-rate :model-value="row.user_rating" disabled show-score size="small" />
              </template>
            </el-table-column>
            <el-table-column prop="ai_score" label="AI评分" width="80" align="center" />
            <el-table-column prop="query_preview" label="问题" min-width="150" show-overflow-tooltip />
            <el-table-column label="问题分类" width="100">
              <template #default="{ row }">
                <el-tag v-if="row.category" size="small" type="warning">{{ row.category }}</el-tag>
              </template>
            </el-table-column>
          </el-table>
        </el-card>
      </el-col>
    </el-row>

    <!-- 反馈列表 -->
    <el-card shadow="hover" class="list-card">
      <template #header>
        <div class="card-header">
          <span class="card-title">用户反馈记录</span>
          <el-select v-model="filterRating" size="small" clearable placeholder="评分筛选" style="width: 120px" @change="fetchData">
            <el-option label="1星" :value="1" />
            <el-option label="2星" :value="2" />
            <el-option label="3星" :value="3" />
            <el-option label="4星" :value="4" />
            <el-option label="5星" :value="5" />
          </el-select>
        </div>
      </template>
      <el-table :data="feedbackList" stripe size="small" v-loading="loading">
        <el-table-column prop="trace_id" label="Trace ID" width="80" />
        <el-table-column prop="rating" label="评分" width="200">
          <template #default="{ row }">
            <el-rate :model-value="row.rating" disabled show-score size="small" />
          </template>
        </el-table-column>
        <el-table-column prop="comment" label="评论" min-width="200" show-overflow-tooltip />
        <el-table-column prop="source" label="来源" width="80">
          <template #default="{ row }">
            <el-tag size="small" :type="row.source === 'user' ? '' : 'success'">{{ row.source }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="时间" width="160">
          <template #default="{ row }">{{ fmtDate(row.created_at) }}</template>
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
        @current-change="fetchFeedbacks"
      />
    </el-card>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import VChart from 'vue-echarts'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { BarChart, PieChart } from 'echarts/charts'
import { GridComponent, TooltipComponent, LegendComponent } from 'echarts/components'
import { getFeedbackList, getFeedbackStats, analyzeFeedback } from '../api/admin'

use([CanvasRenderer, BarChart, PieChart, GridComponent, TooltipComponent, LegendComponent])

const loading = ref(false)
const analyzing = ref(false)
const filterRating = ref(null)
const page = ref(1)
const pageSize = 20
const total = ref(0)

const stats = reactive({ avg_rating: 0, bad_case_count: 0, total_feedback: 0 })
const badCases = ref([])
const feedbackList = ref([])
const ratingDist = ref([0, 0, 0, 0, 0])

function fmtDate(d) {
  if (!d) return '--'
  return new Date(d).toLocaleString('zh-CN')
}

const ratingChartOption = computed(() => ({
  tooltip: { trigger: 'axis' },
  grid: { left: '3%', right: '4%', bottom: '3%', containLabel: true },
  xAxis: {
    type: 'category',
    data: ['1星', '2星', '3星', '4星', '5星'],
  },
  yAxis: { type: 'value', minInterval: 1 },
  series: [{
    name: '评分数量',
    type: 'bar',
    data: ratingDist.value.map((v, i) => ({
      value: v,
      itemStyle: {
        color: ['#F56C6C', '#E6A23C', '#F2C94C', '#67C23A', '#409EFF'][i],
        borderRadius: [4, 4, 0, 0],
      },
    })),
  }],
}))

async function fetchData() {
  loading.value = true
  try {
    // Stats
    const { data: statsData } = await getFeedbackStats()
    if (statsData) {
      stats.avg_rating = statsData.avg_rating ?? statsData.average_rating ?? 0
      stats.bad_case_count = statsData.bad_case_count ?? 0
      stats.total_feedback = statsData.total_feedback ?? statsData.total ?? 0
      if (statsData.rating_distribution) {
        const d = statsData.rating_distribution
        ratingDist.value = [d['1'] || d[1] || 0, d['2'] || d[2] || 0, d['3'] || d[3] || 0, d['4'] || d[4] || 0, d['5'] || d[5] || 0]
      }
    }

    await fetchBadCases()
    await fetchFeedbacks()
  } catch (e) {
    console.warn('Feedback data fetch failed:', e.message)
  } finally {
    loading.value = false
  }
}

async function fetchBadCases() {
  try {
    const { data } = await getFeedbackList({ limit: 10 })
    if (data) badCases.value = data.bad_cases ?? data ?? []
  } catch {
    ElMessage.error('加载失败案例失败')
  }
}

async function fetchFeedbacks() {
  try {
    const params = { limit: pageSize, offset: (page.value - 1) * pageSize }
    if (filterRating.value) params.min_rating = filterRating.value
    const { data } = await getFeedbackList(params)
    if (data) {
      feedbackList.value = data.bad_cases ?? data.items ?? data ?? []
      total.value = data.count ?? data.total ?? feedbackList.value.length
    }
  } catch {
    ElMessage.error('加载反馈列表失败')
  }
}

async function doAnalyze() {
  analyzing.value = true
  try {
    await analyzeFeedback({ days: 30 })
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
.feedback-page {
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

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.list-card {
  max-width: 100%;
}

.table-pagination {
  margin-top: 16px;
  justify-content: flex-end;
}
</style>
