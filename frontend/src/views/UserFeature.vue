<template>
  <div class="feature-page">
    <div class="page-intro">
      <p class="eyebrow">WEALTHAGENT</p>
      <h1>对话历史</h1>
      <p>查找过去的问答、引用来源和计算结果。</p>
    </div>
    <el-card ref="cardRef" shadow="never" class="list-card">
      <div class="section-heading">
        <div><h2>对话历史</h2><p>最近的咨询会话会保存在这里。</p></div>
        <el-button type="primary" @click="$router.push('/chat')">开始新咨询</el-button>
      </div>
      <el-table
        :data="sessions"
        v-loading="loading"
        :height="tableHeight"
        row-key="session_id"
        empty-text="暂无历史对话"
      >
        <el-table-column prop="title" label="会话" min-width="240" show-overflow-tooltip />
        <el-table-column prop="created_at" label="创建时间" width="200" />
        <el-table-column label="操作" width="150" fixed="right">
          <template #default="{ row }">
            <el-button type="primary" link size="small" @click="openSession(row)">打开</el-button>
            <el-button type="danger" link size="small" :icon="Delete" @click="handleDelete(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>
<script setup>
import { ref, nextTick, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Delete } from '@element-plus/icons-vue'
import { getSessions, deleteSession } from '../api/chat.js'

const router = useRouter()
const sessions = ref([])
const loading = ref(false)
const cardRef = ref(null)
const tableHeight = ref(200)

function openSession(row) {
  // 跳转聊天页，ChatView 通过 route.query.session 自动加载该会话
  router.push({ path: '/chat', query: { session: row.session_id } })
}

/** 表格高度 = 卡片内容区剩余高度（表头固定、内容在卡片内滚动） */
function updateTableHeight() {
  const card = cardRef.value?.$el
  if (!card) return
  const body = card.querySelector('.el-card__body')
  if (!body) return
  const bodyRect = body.getBoundingClientRect()
  const heading = card.querySelector('.section-heading')
  let avail
  if (heading) {
    avail = bodyRect.bottom - heading.getBoundingClientRect().bottom - 20
  } else {
    avail = bodyRect.height - 40
  }
  tableHeight.value = Math.max(120, Math.floor(avail))
}

async function loadSessions() {
  loading.value = true
  try {
    const d = await getSessions()
    sessions.value = Array.isArray(d) ? d : (d.data || [])
  } finally {
    loading.value = false
    await nextTick()
    updateTableHeight()
  }
}

async function handleDelete(row) {
  const title = (row.title || `会话 #${row.session_id}`).slice(0, 20)
  try {
    await ElMessageBox.confirm(`确定要删除会话「${title}」吗？删除后不可恢复。`, '删除会话', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
      confirmButtonClass: 'el-button--danger',
    })
  } catch {
    return // 用户取消
  }
  try {
    await deleteSession(row.session_id)
    sessions.value = sessions.value.filter(s => s.session_id !== row.session_id)
    ElMessage.success('会话已删除')
    await nextTick()
    updateTableHeight()
  } catch (e) {
    ElMessage.error('删除失败：' + (e.response?.data?.detail || e.message || '未知错误'))
  }
}

onMounted(async () => {
  await loadSessions()
  window.addEventListener('resize', updateTableHeight)
})

onUnmounted(() => {
  window.removeEventListener('resize', updateTableHeight)
})
</script>
<style scoped>
.feature-page { max-width: 1100px; margin: 0 auto; height: 100%; display: flex; flex-direction: column; }
.page-intro { margin: 8px 0 20px; flex-shrink: 0; }
.eyebrow { color: #C9A961; font-size: 12px; letter-spacing: 1px; }
h1 { margin: 4px 0 8px; color: #172b4d; }
.page-intro p:last-child { color: #6b778c; }
h2 { margin: 0 0 8px; }
.section-heading { display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 22px; flex-shrink: 0; }
.section-heading p { color: #7b8794; margin: 0; }
.list-card { flex: 1; min-height: 0; }
.list-card :deep(.el-card__body) { height: 100%; display: flex; flex-direction: column; overflow: hidden; }
</style>
