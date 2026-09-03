<template>
  <div class="wealth-dashboard">
    <!-- 欢迎横幅 -->
    <section class="welcome-band">
      <div class="welcome-text">
        <p class="eyebrow">WEALTH OVERVIEW</p>
        <h1>{{ greeting }}，这里是你的财富总览</h1>
        <p class="subtitle">总资产、持仓市值、收支与目标进度一目了然。数据来自你与顾问对话中确认录入的财务信息。</p>
      </div>
      <div class="welcome-actions">
        <el-button size="large" @click="$router.push('/chat')">
          <el-icon><ChatDotRound /></el-icon>&nbsp;去咨询
        </el-button>
        <el-button size="large" type="primary" plain @click="$router.push('/reports')">
          <el-icon><Document /></el-icon>&nbsp;生成报告
        </el-button>
      </div>
    </section>

    <!-- 加载中 -->
    <el-skeleton v-if="loading" :rows="6" animated style="margin-top: 20px" />

    <!-- 空状态 -->
    <el-card v-else-if="isEmpty" shadow="never" class="empty-card">
      <div class="empty-inner">
        <div class="empty-icon">◌</div>
        <h2>还没有财务数据</h2>
        <p>去「智能对话」告诉顾问你的资产、收入或支出，确认保存后，这里就会自动汇总展示。</p>
        <el-button type="primary" @click="$router.push('/chat')">开始录入</el-button>
      </div>
    </el-card>

    <template v-else>
      <!-- 核心指标卡 -->
      <el-row :gutter="16" class="metric-row">
        <el-col :xs="12" :sm="8" :lg="4" v-for="m in metrics" :key="m.label">
          <el-card shadow="hover" class="metric-card">
            <div class="metric-icon" :style="{ background: m.color }">
              <el-icon :size="20"><component :is="m.icon" /></el-icon>
            </div>
            <div class="metric-label">{{ m.label }}</div>
            <div class="metric-value" :class="{ money: m.isMoney }">{{ m.value }}</div>
          </el-card>
        </el-col>
      </el-row>

      <!-- 目标进度 + 收支概览 -->
      <el-row :gutter="16" class="section-row">
        <el-col :xs="24" :lg="12">
          <el-card shadow="never" class="panel-card">
            <template #header>
              <div class="panel-head">
                <span class="panel-title"><el-icon><Flag /></el-icon> 财务目标进度</span>
                <el-button link type="primary" @click="$router.push('/chat')">调整目标</el-button>
              </div>
            </template>
            <div v-if="goals.length" class="goal-list">
              <div v-for="g in goals" :key="g.name" class="goal-item">
                <div class="goal-head">
                  <span class="goal-name">{{ g.name }}</span>
                  <span class="goal-money">¥{{ formatMoney(g.current_amount) }} / ¥{{ formatMoney(g.target_amount) }}</span>
                </div>
                <el-progress
                  :percentage="goalPercent(g)"
                  :stroke-width="10"
                  :color="progressColor"
                />
              </div>
            </div>
            <el-empty v-else description="暂无财务目标" :image-size="60" />
          </el-card>
        </el-col>

        <el-col :xs="24" :lg="12">
          <el-card shadow="never" class="panel-card">
            <template #header>
              <div class="panel-head">
                <span class="panel-title"><el-icon><TrendCharts /></el-icon> 收支概览</span>
              </div>
            </template>
            <div class="cashflow-overview">
              <div class="cf-row income">
                <span>总收入</span>
                <strong>¥{{ formatMoney(summary.income) }}</strong>
              </div>
              <div class="cf-row expense">
                <span>总支出</span>
                <strong>¥{{ formatMoney(summary.expense) }}</strong>
              </div>
              <div class="cf-row net">
                <span>净现金流</span>
                <strong :class="summary.net_cashflow >= 0 ? 'pos' : 'neg'">
                  {{ summary.net_cashflow >= 0 ? '+' : '' }}¥{{ formatMoney(summary.net_cashflow) }}
                </strong>
              </div>
            </div>
          </el-card>
        </el-col>
      </el-row>

      <!-- 资产与持仓明细 -->
      <el-row :gutter="16" class="section-row">
        <el-col :xs="24" :lg="12">
          <el-card shadow="never" class="panel-card">
            <template #header>
              <span class="panel-title"><el-icon><Coin /></el-icon> 资产明细</span>
            </template>
            <el-table :data="assets" size="small" empty-text="暂无资产">
              <el-table-column prop="name" label="名称" min-width="120" />
              <el-table-column prop="type" label="类型" width="100" />
              <el-table-column label="金额" align="right" width="140">
                <template #default="{ row }">¥{{ formatMoney(row.amount) }}</template>
              </el-table-column>
            </el-table>
          </el-card>
        </el-col>

        <el-col :xs="24" :lg="12">
          <el-card shadow="never" class="panel-card">
            <template #header>
              <span class="panel-title"><el-icon><DataAnalysis /></el-icon> 持仓明细</span>
            </template>
            <el-table :data="holdings" size="small" empty-text="暂无持仓">
              <el-table-column prop="name" label="名称" min-width="120" />
              <el-table-column prop="quantity" label="数量" width="80" />
              <el-table-column prop="risk_level" label="风险" width="70">
                <template #default="{ row }">
                  <el-tag v-if="row.risk_level" size="small" type="info">{{ row.risk_level }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column label="市值" align="right" width="130">
                <template #default="{ row }">¥{{ formatMoney(row.market_value) }}</template>
              </el-table-column>
            </el-table>
          </el-card>
        </el-col>
      </el-row>
    </template>

    <div class="safety-note">数据基于你录入的信息整理，仅用于个人财务复盘，不构成投资建议。</div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { ChatDotRound, Document, Flag, TrendCharts, Coin, DataAnalysis, Wallet, Money } from '@element-plus/icons-vue'
import { getFinancialData } from '../api/finance'

const loading = ref(true)
const raw = ref(null)

const data = computed(() => raw.value?.data || {})
const summary = computed(() => data.value.summary || {})
const assets = computed(() => data.value.assets || [])
const holdings = computed(() => data.value.holdings || [])
const cashflows = computed(() => data.value.cashflows || [])
const goals = computed(() => (data.value.goals || []).filter(g => (g.status || 'active') !== 'deleted'))

const isEmpty = computed(() => {
  return !assets.value.length && !holdings.value.length && !cashflows.value.length && !goals.value.length
})

const greeting = computed(() => {
  const h = new Date().getHours()
  if (h < 6) return '夜深了'
  if (h < 12) return '早上好'
  if (h < 18) return '下午好'
  return '晚上好'
})

const metrics = computed(() => [
  { label: '总资产', value: '¥' + formatMoney(summary.value.total_assets), isMoney: true, icon: Wallet, color: '#fdf1dc' },
  { label: '现金类资产', value: '¥' + formatMoney(summary.value.asset_amount), isMoney: true, icon: Coin, color: '#e6f4ea' },
  { label: '持仓市值', value: '¥' + formatMoney(summary.value.holdings_market_value), isMoney: true, icon: DataAnalysis, color: '#e8f0fe' },
  { label: '总收入', value: '¥' + formatMoney(summary.value.income), isMoney: true, icon: TrendCharts, color: '#e6f4ea' },
  { label: '总支出', value: '¥' + formatMoney(summary.value.expense), isMoney: true, icon: Money, color: '#fdecea' },
  { label: '净现金流', value: formatMoney(summary.value.net_cashflow), isMoney: true, icon: TrendCharts, color: '#f3e8fd' },
])

function formatMoney(v) {
  const n = Number(v || 0)
  return n.toLocaleString('zh-CN', { minimumFractionDigits: 0, maximumFractionDigits: 2 })
}

function goalPercent(g) {
  const target = Number(g.target_amount || 0)
  if (!target) return 0
  return Math.min(100, Math.round((Number(g.current_amount || 0) / target) * 100))
}

const progressColor = [
  { color: '#C9A961', percentage: 100 },
]

onMounted(async () => {
  loading.value = true
  try {
    const res = await getFinancialData()
    raw.value = res.data || {}
  } catch (e) {
    console.warn('财务数据加载失败:', e.message)
    raw.value = null
  } finally {
    loading.value = false
  }
})
</script>

<style scoped>
.wealth-dashboard { max-width: 1400px; margin: 0 auto; }

.welcome-band {
  display: flex; justify-content: space-between; align-items: center; gap: 24px;
  padding: 32px 36px; border-radius: 12px; margin-bottom: 20px;
  background: linear-gradient(135deg, #0F0F1A 0%, #1A1C2C 60%, #2A2318 100%);
  color: #fff; position: relative; overflow: hidden;
}
.welcome-band::after {
  content: ''; position: absolute; right: -40px; top: -40px; width: 220px; height: 220px;
  background: radial-gradient(circle, rgba(201,169,97,0.18), transparent 70%); border-radius: 50%;
}
.eyebrow { font-size: 12px; letter-spacing: 2px; color: #C9A961; margin: 0 0 8px; }
h1 { font-size: 26px; margin: 0 0 8px; }
.subtitle { color: #B0AEA5; margin: 0; max-width: 700px; line-height: 1.7; font-size: 14px; }
.welcome-actions { display: flex; gap: 12px; flex-shrink: 0; position: relative; z-index: 1; }

.empty-card { min-height: 360px; display: flex; align-items: center; justify-content: center; margin-top: 20px; }
.empty-inner { text-align: center; padding: 40px; }
.empty-icon { font-size: 52px; color: #C9A961; }
.empty-inner h2 { margin: 12px 0 8px; color: #1A1A2E; }
.empty-inner p { color: #8B8378; margin-bottom: 20px; max-width: 480px; margin-left: auto; margin-right: auto; line-height: 1.7; }

.metric-row { margin-bottom: 20px; }
.metric-card { text-align: left; }
.metric-icon { width: 40px; height: 40px; border-radius: 10px; display: flex; align-items: center; justify-content: center; margin-bottom: 12px; color: #8a6d1f; }
.metric-label { font-size: 13px; color: #8B8378; margin-bottom: 6px; }
.metric-value { font-size: 20px; font-weight: 700; color: #1A1A2E; }

.section-row { margin-bottom: 20px; }
.panel-card { height: 100%; }
.panel-head { display: flex; justify-content: space-between; align-items: center; }
.panel-title { font-weight: 600; color: #303133; display: inline-flex; align-items: center; gap: 6px; }

.goal-list { display: flex; flex-direction: column; gap: 18px; }
.goal-head { display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 8px; }
.goal-name { font-size: 14px; color: #303133; font-weight: 500; }
.goal-money { font-size: 13px; color: #8B8378; font-family: 'SF Mono', Consolas, monospace; }

.cashflow-overview { display: flex; flex-direction: column; gap: 14px; }
.cf-row { display: flex; justify-content: space-between; align-items: center; padding: 14px 16px; border-radius: 8px; }
.cf-row span { font-size: 14px; color: #606266; }
.cf-row strong { font-size: 18px; color: #303133; font-family: 'SF Mono', Consolas, monospace; }
.cf-row.income { background: #f0f9f1; }
.cf-row.expense { background: #fdf3f3; }
.cf-row.net { background: #f7f8fa; }
.cf-row strong.pos { color: #c0392b; }
.cf-row strong.neg { color: #27ae60; }

.safety-note { color: #8B8378; font-size: 12px; margin-top: 20px; padding: 8px 0; }
@media (max-width: 700px) {
  .welcome-band { flex-direction: column; align-items: flex-start; padding: 24px; }
  h1 { font-size: 22px; }
}
</style>
