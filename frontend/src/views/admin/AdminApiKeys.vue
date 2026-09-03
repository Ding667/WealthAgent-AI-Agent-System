<template>
  <div class="admin-api-keys">
    <h2 class="page-title">API Key 管理</h2>

    <el-card shadow="hover" class="config-card">
      <template #header><span class="card-title">系统 API 配置</span></template>

      <div v-loading="loading" class="config-form">
        <div class="form-item">
          <label>DeepSeek API Key</label>
          <div class="key-input-row">
            <el-input
              v-model="form.key"
              :type="showKey ? 'text' : 'password'"
              placeholder="sk-xxx"
              size="small"
            />
            <el-button size="small" @click="showKey = !showKey">
              {{ showKey ? '隐藏' : '显示' }}
            </el-button>
          </div>
        </div>

        <div class="form-item">
          <label>API Base URL</label>
          <el-input v-model="form.base_url" placeholder="https://api.deepseek.com" size="small" />
        </div>

        <div class="form-item">
          <label>模型</label>
          <el-input v-model="form.model" placeholder="deepseek-chat" size="small" />
        </div>

        <div class="form-item">
          <label>当前密钥（掩码）</label>
          <el-input :model-value="currentMasked" disabled size="small" />
        </div>

        <el-button type="primary" size="small" :loading="saving" @click="saveKeys">
          保存配置
        </el-button>
      </div>
    </el-card>

    <el-card shadow="hover" class="info-card">
      <template #header><span class="card-title">安全用量统计</span></template>
      <div v-loading="loading" class="stats-grid">
        <div class="stat-item">
          <span class="stat-num">{{ securityStats.total || 0 }}</span>
          <span class="stat-lbl">总安全事件</span>
        </div>
        <div class="stat-item">
          <span class="stat-num">{{ securityStats.blocked || 0 }}</span>
          <span class="stat-lbl">已拦截</span>
        </div>
        <div class="stat-item">
          <span class="stat-num">{{ securityStats.monitored || 0 }}</span>
          <span class="stat-lbl">已监控</span>
        </div>
        <div class="stat-item">
          <span class="stat-num">{{ securityStats.redacted || 0 }}</span>
          <span class="stat-lbl">已脱敏</span>
        </div>
      </div>
    </el-card>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { getApiKeys, updateApiKey, getSecurityStats } from '../../api/admin.js'

const loading = ref(false)
const saving = ref(false)
const showKey = ref(false)
const currentMasked = ref('')

const form = ref({
  key: '',
  base_url: 'https://api.deepseek.com',
  model: 'deepseek-chat',
})

const securityStats = ref({})

onMounted(async () => {
  loading.value = true
  try {
    const { data } = await getApiKeys()
    const d = data?.data || data || {}
    const keys = d.keys || []
    if (keys.length > 0) {
      const k = keys[0]
      currentMasked.value = k.key || '未配置'
      form.value.base_url = k.base_url || 'https://api.deepseek.com'
      form.value.model = k.model || 'deepseek-chat'
    }
    // 安全统计
    const s = await getSecurityStats()
    const sd = s?.data?.data || s?.data || {}
    securityStats.value = sd
  } catch (e) {
    console.warn('Load API keys failed:', e)
  } finally {
    loading.value = false
  }
})

async function saveKeys() {
  saving.value = true
  try {
    await updateApiKey(form.value)
    ElMessage.success('API Key 配置已保存（需重启后端生效）')
  } catch (e) {
    ElMessage.error('保存失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    saving.value = false
  }
}
</script>

<style scoped>
.admin-api-keys { max-width: 800px; }
.page-title { font-size: 20px; font-weight: 700; color: #1A1D2E; margin-bottom: 20px; }
.config-card, .info-card { border-radius: 8px; margin-bottom: 16px; }
.card-title { font-weight: 600; color: #303133; font-size: 14px; }
.config-form { display: flex; flex-direction: column; gap: 16px; }
.form-item label { display: block; font-size: 12px; color: #909399; margin-bottom: 4px; font-weight: 500; }
.key-input-row { display: flex; gap: 8px; }
.key-input-row .el-input { flex: 1; }
.stats-grid { display: flex; gap: 24px; }
.stat-item { flex: 1; text-align: center; }
.stat-num { font-size: 24px; font-weight: 700; color: #C9A961; display: block; }
.stat-lbl { font-size: 12px; color: #909399; margin-top: 4px; display: block; }
</style>