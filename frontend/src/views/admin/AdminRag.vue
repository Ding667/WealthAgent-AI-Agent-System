<template>
  <div class="admin-rag">
    <!-- 页面头部 -->
    <div class="page-header">
      <h2 class="page-title">RAG 全局管理</h2>
      <div class="header-actions">
        <el-button type="primary" size="small" @click="showUploadDialog = true">
          <el-icon><Plus /></el-icon>上传文档
        </el-button>
        <el-select v-model="statusFilter" placeholder="状态筛选" clearable size="small" style="width: 120px" @change="fetchDocs">
          <el-option label="已完成" value="completed" />
          <el-option label="处理中" value="processing" />
          <el-option label="待处理" value="pending" />
          <el-option label="失败" value="failed" />
        </el-select>
      </div>
    </div>

    <!-- 统计卡片 -->
    <div class="stats-row">
      <div class="stat-card">
        <div class="stat-value">{{ stats.total_documents }}</div>
        <div class="stat-label">文档总数</div>
      </div>
      <div class="stat-card stat-success">
        <div class="stat-value">{{ stats.completed_documents }}</div>
        <div class="stat-label">已完成</div>
      </div>
      <div class="stat-card stat-warning">
        <div class="stat-value">{{ stats.processing_documents + stats.pending_documents }}</div>
        <div class="stat-label">处理中/待处理</div>
      </div>
      <div class="stat-card stat-danger">
        <div class="stat-value">{{ stats.failed_documents }}</div>
        <div class="stat-label">失败</div>
      </div>
      <div class="stat-card">
        <div class="stat-value">{{ stats.total_chunks }}</div>
        <div class="stat-label">分块数</div>
      </div>
      <div class="stat-card">
        <div class="stat-value">{{ stats.total_embeddings }}</div>
        <div class="stat-label">向量数</div>
      </div>
    </div>

    <!-- 文档列表 -->
    <el-card shadow="hover" class="list-card">
      <el-table :data="documents" stripe v-loading="loading" height="100%" empty-text="暂无知识库文档">
        <el-table-column type="index" label="ID" width="70" :index="(idx) => (page - 1) * pageSize + idx + 1" />
        <el-table-column prop="name" label="文档名称" min-width="140" show-overflow-tooltip />
        <el-table-column label="用户" min-width="90">
          <template #default="{ row }">{{ row.username || '未知' }}</template>
        </el-table-column>
        <el-table-column prop="file_type" label="类型" min-width="65" align="center">
          <template #default="{ row }">
            <el-tag :type="row.file_type === 'pdf' ? 'danger' : 'success'" size="small">
              {{ (row.file_type || '').toUpperCase() }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="file_size" label="大小" min-width="70" align="center">
          <template #default="{ row }">{{ formatSize(row.file_size) }}</template>
        </el-table-column>
        <el-table-column label="处理状态" min-width="85" align="center">
          <template #default="{ row }">
            <el-tag :type="statusTag(row.processing_status)" size="small" effect="plain">
              {{ statusText(row.processing_status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="chunk_count" label="分块数" min-width="65" align="center" />
        <el-table-column label="可见范围" min-width="70" align="center">
          <template #default="{ row }">
            <el-tag :type="row.scope === 'global' ? 'success' : 'info'" size="small" effect="plain">
              {{ row.scope === 'global' ? '全局' : '私有' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="上传时间" min-width="140">
          <template #default="{ row }">{{ fmtDate(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="130" fixed="right">
          <template #default="{ row }">
            <el-button type="primary" link size="small" @click.stop="viewChunks(row)">分块</el-button>
            <el-popconfirm
              title="确认删除该文档？"
              confirm-button-text="确认"
              @confirm="doDelete(row.id)"
            >
              <template #reference>
                <el-button type="danger" link size="small" @click.stop>删除</el-button>
              </template>
            </el-popconfirm>
          </template>
        </el-table-column>
      </el-table>

      <div class="pagination-wrap">
        <el-pagination
          v-model:current-page="page"
          :page-size="pageSize"
          :total="total"
          layout="prev, slot, next"
          size="small"
          @current-change="fetchDocs"
        >
          <span class="page-indicator">{{ page }} / {{ Math.ceil(total / pageSize) || 1 }}</span>
        </el-pagination>
      </div>
    </el-card>

    <!-- 上传文档对话框 -->
    <el-dialog v-model="showUploadDialog" title="上传文档" width="480px" :close-on-click-modal="false">
      <el-form label-width="90px">
        <el-form-item label="目标用户">
          <el-select
            v-model="uploadUserId"
            filterable
            clearable
            placeholder="全部用户=所有用户可见，指定用户=仅该用户可见"
            style="width: 100%"
          >
            <el-option label="全部用户（所有用户可见）" value="all" />
            <el-option
              v-for="u in userList"
              :key="u.id"
              :label="`${u.username} (ID: ${u.id})`"
              :value="u.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="选择文件">
          <input
            ref="fileInputRef"
            type="file"
            accept=".txt,.md,.pdf,.docx"
            @change="onFileChange"
            style="font-size: 13px"
          />
          <div v-if="selectedFileName" class="file-hint">
            已选择: {{ selectedFileName }}
          </div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showUploadDialog = false" :disabled="uploading">取消</el-button>
        <el-button type="primary" :loading="uploading" :disabled="!selectedFile" @click="doUpload">
          上传
        </el-button>
      </template>
    </el-dialog>

    <!-- 分块预览对话框 -->
    <el-dialog v-model="showChunksDialog" title="分块预览" width="700px" :close-on-click-modal="false" :destroy-on-close="true">
      <template #header>
        <div style="display:flex;align-items:center;gap:8px">
          <span>分块预览</span>
          <span style="font-size:13px;color:#909399;font-weight:400">
            {{ currentDocName }} — 共 {{ totalChunks }} 个分块（点击展开查看内容）
          </span>
        </div>
      </template>
      <div class="chunks-dialog-body">
        <div v-loading="chunksLoading" class="chunks-container">
          <div v-if="chunks.length === 0 && !chunksLoading" class="chunks-empty">
            暂无分块数据
          </div>
          <el-collapse v-else v-model="activeCollapse">
            <el-collapse-item v-for="(c, i) in chunks" :key="c.index" :name="String(i)">
              <template #title>
                <div class="chunk-title">
                  <span class="chunk-index">#{{ i + 1 }}</span>
                  <span class="chunk-meta">{{ c.char_count }} 字符</span>
                </div>
              </template>
              <div class="chunk-content">{{ c.content || '（空内容）' }}</div>
            </el-collapse-item>
          </el-collapse>
        </div>
      </div>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { Plus } from '@element-plus/icons-vue'
import { getAllRagDocuments, deleteRagDocument, uploadRagDocument, getRagDocumentChunks, getRagStats, getUsers } from '../../api/admin.js'

const loading = ref(false)
const documents = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(18)
const statusFilter = ref('')

// 上传状态
const showUploadDialog = ref(false)
const uploading = ref(false)
const uploadUserId = ref(null)
const selectedFile = ref(null)
const selectedFileName = ref('')
const fileInputRef = ref(null)
const userList = ref([])

// 分块预览状态
const showChunksDialog = ref(false)
const chunksLoading = ref(false)
const activeCollapse = ref([])  // 默认全部收起
const currentDocName = ref('')
const totalChunks = ref(0)
const chunks = ref([])

// 统计状态
const stats = ref({
  total_documents: 0,
  completed_documents: 0,
  pending_documents: 0,
  processing_documents: 0,
  failed_documents: 0,
  total_chunks: 0,
  total_embeddings: 0,
})

function statusTag(s) {
  const map = { pending: 'info', processing: 'warning', completed: 'success', failed: 'danger' }
  return map[s] || 'info'
}

function statusText(s) {
  const map = { pending: '待处理', processing: '处理中', completed: '已完成', failed: '失败' }
  return map[s] || (s || '未知')
}

function formatSize(bytes) {
  if (!bytes || bytes === 0) return '--'
  if (bytes < 1024) return bytes + ' B'
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB'
  return (bytes / (1024 * 1024)).toFixed(1) + ' MB'
}

function fmtDate(d) {
  if (!d) return '--'
  return new Date(d).toLocaleString('zh-CN')
}

function onFileChange(e) {
  const file = e.target.files?.[0]
  if (file) {
    selectedFile.value = file
    selectedFileName.value = file.name
  }
}

async function fetchUsers() {
  try {
    const { data } = await getUsers({ page: 1, page_size: 100 })
    const d = data?.data || data || {}
    userList.value = d.users || []
  } catch {
    // 用户列表加载失败不影响上传功能
  }
}

async function doUpload() {
  if (!selectedFile.value) {
    ElMessage.warning('请先选择文件')
    return
  }

  uploading.value = true
  try {
    const form = new FormData()
    form.append('file', selectedFile.value)
    if (uploadUserId.value && uploadUserId.value !== 'all') {
      form.append('user_id', uploadUserId.value)
    }

    await uploadRagDocument(form)
    ElMessage.success('上传成功')
    showUploadDialog.value = false
    selectedFile.value = null
    selectedFileName.value = ''
    uploadUserId.value = null
    if (fileInputRef.value) fileInputRef.value.value = ''
    await fetchDocs()
  } catch (e) {
    ElMessage.error('上传失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    uploading.value = false
  }
}

async function fetchDocs() {
  loading.value = true
  try {
    const { data } = await getAllRagDocuments({
      page: page.value,
      page_size: pageSize.value,
      status: statusFilter.value,
    })
    const d = data?.data || data || {}
    documents.value = d.documents || []
    total.value = d.total || 0
  } catch (e) {
    ElMessage.error('加载文档列表失败')
  } finally {
    loading.value = false
  }
}

async function doDelete(id) {
  try {
    await deleteRagDocument(id)
    ElMessage.success('已删除')
    await fetchDocs()
  } catch (e) {
    ElMessage.error('删除失败: ' + (e.response?.data?.detail || e.message))
  }
}

async function viewChunks(row) {
  chunksLoading.value = true
  showChunksDialog.value = true
  currentDocName.value = row.name || '未知文档'
  chunks.value = []
  try {
    const { data } = await getRagDocumentChunks(row.id, 50)
    const d = data?.data || data || {}
    currentDocName.value = d.doc_name || row.name || '未知文档'
    totalChunks.value = d.total_chunks || 0
    chunks.value = d.chunks || []
  } catch (e) {
    ElMessage.error('加载分块失败: ' + (e.response?.data?.detail || e.message))
    showChunksDialog.value = false
  } finally {
    chunksLoading.value = false
  }
}

async function fetchStats() {
  try {
    const { data } = await getRagStats()
    const d = data?.data || data || {}
    stats.value = {
      total_documents: d.total_documents || 0,
      completed_documents: d.completed_documents || 0,
      pending_documents: d.pending_documents || 0,
      processing_documents: d.processing_documents || 0,
      failed_documents: d.failed_documents || 0,
      total_chunks: d.total_chunks || 0,
      total_embeddings: d.total_embeddings || 0,
    }
  } catch {
    // 统计加载失败不阻塞页面
  }
}

onMounted(() => {
  fetchDocs()
  fetchUsers()
  fetchStats()
})
</script>

<style scoped>
.admin-rag {
  height: 100%;
  display: flex;
  flex-direction: column;
}
.page-header {
  flex-shrink: 0;
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
  flex-wrap: wrap;
  gap: 8px;
}
.page-title {
  font-size: 20px;
  font-weight: 700;
  color: #1A1D2E;
  margin: 0;
}
.header-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}
.stats-row {
  display: flex;
  gap: 12px;
  margin-bottom: 12px;
  flex-shrink: 0;
}
.stat-card {
  flex: 1;
  background: #FFFFFF;
  border: 1px solid #E5E7EB;
  border-radius: 8px;
  padding: 12px 16px;
  text-align: center;
  min-width: 0;
}
.stat-value {
  font-size: 22px;
  font-weight: 700;
  color: #1F2937;
  line-height: 1.3;
}
.stat-label {
  font-size: 12px;
  color: #909399;
  margin-top: 4px;
}
.stat-success .stat-value { color: #10B981; }
.stat-warning .stat-value { color: #F59E0B; }
.stat-danger .stat-value { color: #EF4444; }
.list-card {
  flex: 1;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  border-radius: 8px;
}
.list-card :deep(.el-card__body) {
  flex: 1;
  display: flex;
  flex-direction: column;
  padding: 12px;
  overflow: hidden;
}
.list-card :deep(.el-card__body > .el-table) {
  flex: 1;
}
.list-card :deep(.el-table .el-table__body td) {
  padding: 10px 0;
}
.list-card :deep(.el-table .el-table__body tr) {
  height: 46px;
}
.list-card :deep(.el-table__header th) {
  padding: 8px 0;
}
.list-card :deep(.el-table .el-table__body-wrapper) {
  overflow-y: auto;
}
.pagination-wrap {
  flex-shrink: 0;
  display: flex;
  justify-content: center;
  align-items: center;
  padding-top: 10px;
  padding-bottom: 0;
}
.pagination-wrap :deep(.el-pagination .btn-prev),
.pagination-wrap :deep(.el-pagination .btn-next) { cursor: pointer; }
.page-indicator { font-size: 13px; color: #606266; padding: 0 8px; white-space: nowrap; }
.file-hint {
  font-size: 12px;
  color: #909399;
  margin-top: 4px;
}
.chunks-dialog-body {
  height: 600px;
  overflow: hidden;
}
.chunks-empty {
  text-align: center;
  color: #909399;
  padding: 40px 0;
  font-size: 14px;
}
.chunks-dialog-body {
  height: 600px;
  overflow: hidden;
}
.chunks-container {
  max-height: 520px;
  overflow-y: auto;
}
.chunks-container :deep(.el-collapse-item__header) {
  padding: 0 8px;
  font-size: 13px;
  font-weight: 500;
  height: 36px;
}
.chunks-container :deep(.el-collapse-item__content) {
  padding: 8px 12px 12px;
}
.chunk-title {
  display: flex;
  align-items: center;
  gap: 12px;
  width: 100%;
}
.chunk-index {
  font-size: 13px;
  font-weight: 600;
  color: #7C3AED;
}
.chunk-meta {
  font-size: 12px;
  color: #909399;
}
.chunk-content {
  font-size: 13px;
  line-height: 1.6;
  color: #374151;
  white-space: pre-wrap;
  word-break: break-word;
  max-height: 300px;
  overflow-y: auto;
}
</style>