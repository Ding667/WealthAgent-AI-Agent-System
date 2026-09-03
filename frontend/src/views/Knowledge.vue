<template>
  <div class="knowledge-page">
    <!-- 统计卡片 -->
    <el-row :gutter="16" class="stats-row">
      <el-col :xs="12" :sm="6" v-for="s in statCards" :key="s.key">
        <el-card shadow="hover" class="stat-card">
          <div class="stat-body">
            <div class="stat-icon" :style="{ background: s.color }">
              <el-icon :size="22"><component :is="s.icon" /></el-icon>
            </div>
            <div class="stat-info">
              <div class="stat-value">{{ s.value }}</div>
              <div class="stat-label">{{ s.label }}</div>
            </div>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <!-- 上传区域 -->
    <el-card shadow="hover" class="upload-card">
      <template #header>
        <span class="card-title">上传文档</span>
      </template>
      <el-upload
        ref="uploadRef"
        class="upload-area"
        drag
        :auto-upload="false"
        :on-change="onFileChange"
        :limit="5"
        accept=".txt,.md,.pdf"
      >
        <el-icon class="upload-icon"><UploadFilled /></el-icon>
        <div class="upload-text">将文件拖到此处，或 <em>点击上传</em></div>
        <template #tip>
          <div class="upload-tip">支持 .txt / .md / .pdf，单文件 ≤ 50MB，上传后异步处理</div>
        </template>
      </el-upload>

      <div v-if="selectedFile" class="file-preview">
        <el-tag closable @close="selectedFile = null" type="info">
          {{ selectedFile.name }} ({{ formatSize(selectedFile.size) }})
        </el-tag>
        <el-button type="primary" size="small" :loading="uploading" @click="doUpload" style="margin-left: 12px">
          上传并处理
        </el-button>
      </div>
    </el-card>

    <!-- 文档列表 -->
    <el-card ref="cardRef" shadow="hover" class="list-card">
      <template #header>
        <div class="card-header">
          <span class="card-title">知识库文档列表</span>
          <el-button size="small" @click="fetchList" :loading="loading" :icon="RefreshRight">刷新</el-button>
        </div>
      </template>

      <!-- 处理中提示 -->
      <el-alert
        v-if="hasPendingDocs()"
        type="warning"
        :closable="false"
        show-icon
        style="margin-bottom: 12px"
      >
        <template #title>
          有文档正在后台处理中，页面每5秒自动刷新状态
          <el-icon class="is-loading" style="margin-left:8px;vertical-align:middle"><Loading /></el-icon>
        </template>
      </el-alert>

      <el-table :data="documents" stripe v-loading="loading" :height="tableHeight" empty-text="暂无文档，请上传">
        <el-table-column prop="id" label="ID" width="60" />
        <el-table-column prop="name" label="文档名称" min-width="300" show-overflow-tooltip>
          <template #default="{ row }">
            <el-icon style="margin-right: 6px; vertical-align: middle">
              <Document />
            </el-icon>
            {{ row.name }}
          </template>
        </el-table-column>
        <el-table-column prop="file_type" label="类型" width="80">
          <template #default="{ row }">
            <el-tag :type="fileTypeTag(row.file_type)" size="small">{{ (row.file_type || '').toUpperCase() }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="file_size" label="大小" width="90">
          <template #default="{ row }">{{ formatSize(row.file_size) }}</template>
        </el-table-column>
        <el-table-column label="处理状态" width="120">
          <template #default="{ row }">
            <el-tag :type="processStatusTag(row.processing_status)" size="small" effect="plain">
              <el-icon v-if="row.processing_status === 'processing'" class="is-loading" style="margin-right:4px">
                <Loading />
              </el-icon>
              {{ processStatusText(row.processing_status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="chunk_count" label="分块数" width="80" align="center" />
        <el-table-column label="生命周期" width="90">
          <template #default="{ row }">
            <el-tag :type="row.status === 'active' ? 'success' : 'info'" size="small">
              {{ row.status === 'active' ? '正常' : '已删除' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="上传时间" width="170">
          <template #default="{ row }">{{ fmtDate(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="180" fixed="right">
          <template #default="{ row }">
            <!-- 已完成文档：查看详情 -->
            <el-button
              v-if="row.processing_status === 'completed'"
              type="primary" link size="small"
              @click="openDetail(row)"
            >详情</el-button>

            <!-- 失败文档：显示错误信息 -->
            <el-tooltip
              v-if="row.processing_status === 'failed' && row.error_message"
              :content="row.error_message"
              placement="top"
            >
              <el-tag type="danger" size="small" style="cursor:help">错误详情</el-tag>
            </el-tooltip>

            <!-- 正常文档：删除按钮 -->
            <el-popconfirm
              v-if="row.status === 'active'"
              title="确认删除该文档？将同时清除所有向量数据。"
              confirm-button-text="确认删除"
              cancel-button-text="取消"
              @confirm="doDelete(row.id)"
            >
              <template #reference>
                <el-button type="danger" link size="small">删除</el-button>
              </template>
            </el-popconfirm>

            <!-- 处理中文档：无可用操作 -->
            <span v-if="row.processing_status === 'pending' || row.processing_status === 'processing'"
                  style="color:#909399;font-size:12px">处理中...</span>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- 文档详情弹窗 -->
    <el-dialog
      v-model="detailVisible"
      :title="'文档详情: ' + (detailDoc?.name || '')"
      width="700px"
      destroy-on-close
    >
      <template v-if="detailDoc">
        <el-descriptions :column="2" border size="small">
          <el-descriptions-item label="文档ID">{{ detailDoc.id }}</el-descriptions-item>
          <el-descriptions-item label="文件类型">
            <el-tag :type="fileTypeTag(detailDoc.file_type)" size="small">{{ (detailDoc.file_type || '').toUpperCase() }}</el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="文件大小">{{ formatSize(detailDoc.file_size) }}</el-descriptions-item>
          <el-descriptions-item label="Chunk 数量">{{ detailDoc.chunk_count || 0 }}</el-descriptions-item>
          <el-descriptions-item label="处理状态">
            <el-tag :type="processStatusTag(detailDoc.processing_status)" size="small">{{ processStatusText(detailDoc.processing_status) }}</el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="上传时间">{{ fmtDate(detailDoc.created_at) }}</el-descriptions-item>
        </el-descriptions>

        <el-divider content-position="left">内容预览（前 {{ detailChunks.length }} 个分块）</el-divider>
        <div v-loading="detailLoading" style="max-height: 400px; overflow-y: auto">
          <div v-if="detailChunks.length === 0 && !detailLoading" style="color:#909399;text-align:center;padding:20px">
            暂无分块内容
          </div>
          <div v-for="(chunk, ci) in detailChunks" :key="ci" class="chunk-preview-item">
            <div class="chunk-preview-header">
              <el-tag size="small" type="info">Chunk #{{ chunk.index }}</el-tag>
              <span class="chunk-preview-char-count">{{ chunk.char_count }} 字符</span>
            </div>
            <div class="chunk-preview-content">{{ chunk.content }}</div>
          </div>
        </div>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, nextTick, onMounted, onUnmounted } from 'vue'
import { ElMessage } from 'element-plus'
import { Document, UploadFilled, Loading, RefreshRight, DataBoard, Files, Collection } from '@element-plus/icons-vue'
import { getKnowledgeList, uploadKnowledge, deleteKnowledge, getKnowledgeStats, getKnowledgeChunks } from '../api/admin'

const loading = ref(false)
const uploading = ref(false)
const documents = ref([])
const selectedFile = ref(null)
const cardRef = ref(null)
const tableHeight = ref(240)

/** 表格高度 = 卡片内容区扣除「处理中提示条」后的剩余高度（文档多时表格内部滚动） */
function updateTableHeight() {
  const card = cardRef.value?.$el
  if (!card) return
  const body = card.querySelector('.el-card__body')
  if (!body) return
  const bodyRect = body.getBoundingClientRect()
  let endY = bodyRect.top + 20 // 顶部 padding
  const alert = card.querySelector('.el-alert')
  if (alert && alert.offsetParent !== null) {
    endY = alert.getBoundingClientRect().bottom + 12 // 提示条 + 下边距
  }
  tableHeight.value = Math.max(140, Math.floor(bodyRect.bottom - 20 - endY))
}
const stats = ref({
  total_documents: 0,
  completed_documents: 0,
  pending_documents: 0,
  processing_documents: 0,
  failed_documents: 0,
  total_chunks: 0,
  total_embeddings: 0,
})

// 文档详情弹窗
const detailVisible = ref(false)
const detailDoc = ref(null)
const detailChunks = ref([])
const detailLoading = ref(false)

// 统计卡片配置
const statCards = computed(() => [
  { key: 'total', value: stats.value.total_documents, label: '文档总数', icon: DataBoard, color: '#409eff' },
  { key: 'completed', value: stats.value.completed_documents, label: '已完成', icon: Collection, color: '#67c23a' },
  { key: 'chunks', value: stats.value.total_chunks, label: 'Chunk 总数', icon: Files, color: '#e6a23c' },
  { key: 'embeddings', value: stats.value.total_embeddings, label: '向量总数', icon: DataBoard, color: '#909399' },
])

// 轮询定时器（用于 pending/processing 文档）
let pollTimer = null

function fileTypeTag(t) {
  if (t === 'pdf') return 'danger'
  if (t === 'md') return ''
  return 'success'
}

function fmtDate(d) {
  if (!d) return '--'
  return new Date(d).toLocaleString('zh-CN')
}

function formatSize(bytes) {
  if (!bytes || bytes === 0) return '--'
  if (bytes < 1024) return bytes + ' B'
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB'
  return (bytes / (1024 * 1024)).toFixed(1) + ' MB'
}

function processStatusTag(s) {
  const map = { pending: 'info', processing: 'warning', completed: 'success', failed: 'danger' }
  return map[s] || 'info'
}

function processStatusText(s) {
  const map = { pending: '待处理', processing: '处理中', completed: '已完成', failed: '处理失败' }
  return map[s] || (s || '未知')
}

function onFileChange(file) {
  selectedFile.value = file.raw
}

async function doUpload() {
  if (!selectedFile.value) return
  uploading.value = true
  try {
    const res = await uploadKnowledge(selectedFile.value)
    const data = res.data || res
    const status = data.processing_status || 'pending'
    if (status === 'pending') {
      ElMessage.success('文件已提交，后台处理中…')
    } else {
      ElMessage.success('上传成功')
    }
    selectedFile.value = null
    await fetchList()
    // 触发轮询
    startPollingIfNeeded()
  } catch (e) {
    ElMessage.error('上传失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    uploading.value = false
  }
}

async function fetchStats() {
  try {
    const { data } = await getKnowledgeStats()
    stats.value = data || {}
  } catch (e) {
    console.warn('Knowledge stats fetch failed:', e.message)
    ElMessage.warning('知识库统计加载失败')
  }
}

async function fetchList() {
  loading.value = true
  try {
    const { data } = await getKnowledgeList()
    documents.value = Array.isArray(data) ? data : data?.data ?? data?.items ?? []
    // 同时刷新统计
    await fetchStats()
  } catch (e) {
    console.warn('Knowledge list fetch failed:', e.message)
    ElMessage.warning('知识库列表加载失败')
  } finally {
    loading.value = false
    await nextTick()
    updateTableHeight()
  }
}

async function doDelete(id) {
  try {
    await deleteKnowledge(id)
    ElMessage.success('删除成功')
    await fetchList()
  } catch (e) {
    ElMessage.error('删除失败: ' + (e.response?.data?.message || e.message))
  }
}

async function openDetail(row) {
  detailDoc.value = row
  detailVisible.value = true
  detailChunks.value = []
  detailLoading.value = true
  try {
    const res = await getKnowledgeChunks(row.id, 10)
    const data = res.data || res
    detailChunks.value = data.chunks || []
  } catch (e) {
    console.warn('获取文档分块失败:', e.message)
    detailChunks.value = []
  } finally {
    detailLoading.value = false
  }
}

// 检查是否有未完成的文档，有则启动轮询
function hasPendingDocs() {
  return documents.value.some(
    d => d.processing_status === 'pending' || d.processing_status === 'processing'
  )
}

function startPollingIfNeeded() {
  stopPolling()
  if (hasPendingDocs()) {
    pollTimer = setInterval(fetchList, 5000) // 每5秒轮询
  }
}

function stopPolling() {
  if (pollTimer) {
    clearInterval(pollTimer)
    pollTimer = null
  }
}

onMounted(async () => {
  await fetchList()
  startPollingIfNeeded()
  window.addEventListener('resize', updateTableHeight)
})

onUnmounted(() => {
  stopPolling()
  window.removeEventListener('resize', updateTableHeight)
})
</script>

<style scoped>
.knowledge-page {
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
}

/* 统计卡片 */
.stats-row {
  margin-bottom: 20px;
  flex-shrink: 0;
}

.stat-card {
  border-radius: 8px;
}

.stat-body {
  display: flex;
  align-items: center;
  gap: 14px;
}

.stat-icon {
  width: 44px;
  height: 44px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
  flex-shrink: 0;
}

.stat-info {
  flex: 1;
  min-width: 0;
}

.stat-value {
  font-size: 22px;
  font-weight: 700;
  color: #303133;
  line-height: 1.2;
}

.stat-label {
  font-size: 12px;
  color: #909399;
  margin-top: 2px;
}

/* 上传 */
.upload-card {
  margin-bottom: 20px;
  flex-shrink: 0;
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

.upload-area {
  width: 100%;
}

.upload-icon {
  font-size: 48px;
  color: #c0c4cc;
  margin-bottom: 8px;
}

.upload-text {
  color: #909399;
  font-size: 14px;
}

.upload-tip {
  font-size: 12px;
  color: #c0c4cc;
  margin-top: 8px;
}

.file-preview {
  margin-top: 16px;
  display: flex;
  align-items: center;
}

.list-card {
  max-width: 100%;
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.list-card :deep(.el-card__body) {
  flex: 1;
  min-height: 0;
  overflow: hidden;
}

/* 文档详情弹窗 - 分块预览 */
.chunk-preview-item {
  margin-bottom: 12px;
  border: 1px solid #e4e7ed;
  border-radius: 6px;
  overflow: hidden;
}

.chunk-preview-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 6px 12px;
  background: #f5f7fa;
  border-bottom: 1px solid #e4e7ed;
}

.chunk-preview-char-count {
  font-size: 12px;
  color: #909399;
}

.chunk-preview-content {
  padding: 10px 12px;
  font-size: 13px;
  color: #303133;
  line-height: 1.7;
  white-space: pre-wrap;
  word-break: break-word;
  max-height: 120px;
  overflow-y: auto;
  background: #fff;
}
</style>
