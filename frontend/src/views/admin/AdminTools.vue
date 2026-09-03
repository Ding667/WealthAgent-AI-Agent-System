<template>
  <div class="admin-tools">
    <!-- 页面头部 -->
    <div class="page-header">
      <h2 class="page-title">Tool 全局管理</h2>
      <div class="header-actions">
        <el-input
          v-model="keyword"
          placeholder="搜索工具名称或描述"
          clearable
          size="default"
          style="width: 320px"
          @clear="doSearch"
          @input="doSearch"
        >
          <template #prefix><el-icon><Search /></el-icon></template>
        </el-input>
        <el-button type="primary" size="small" @click="showAddDialog = true">
          + 添加工具
        </el-button>
        <el-button type="success" size="small" @click="showUploadDialog = true">
          📄 上传工具
        </el-button>
      </div>
    </div>

    <!-- 统计卡片 -->
    <div class="stats-row">
      <div class="stat-card">
        <div class="stat-value">{{ tools.length }}</div>
        <div class="stat-label">工具总数</div>
      </div>
      <div class="stat-card stat-success">
        <div class="stat-value">{{ builtinCount }}</div>
        <div class="stat-label">内置工具</div>
      </div>
      <div class="stat-card stat-warning">
        <div class="stat-value">{{ customCount }}</div>
        <div class="stat-label">自定义工具</div>
      </div>
      <div class="stat-card stat-info">
        <div class="stat-value">{{ totalParams }}</div>
        <div class="stat-label">参数总数</div>
      </div>
    </div>

    <!-- 工具卡片网格 -->
    <div class="tools-grid" v-loading="loading">
      <div v-if="filteredTools.length === 0 && !loading" class="empty-state">
        暂无工具
      </div>
      <div
        v-for="tool in filteredTools"
        :key="tool.name"
        class="tool-card"
      >
        <div class="tool-card-header">
          <div class="tool-avatar">{{ tool.icon }}</div>
          <div class="tool-heading">
            <div class="tool-title">{{ tool.displayName }}</div>
            <div class="tool-subtitle">
              {{ tool.name }}
            </div>
          </div>
          <div class="tool-actions">
            <el-tag
              :type="tool.enabled !== false ? 'success' : 'danger'"
              size="small"
              effect="plain"
              class="tool-status-tag clickable"
              @click="handleToggleStatus(tool)"
            >
              {{ tool.enabled !== false ? '启用' : '禁用' }}
            </el-tag>
            <el-button
              type="danger"
              size="small"
              text
              :icon="Delete"
              class="tool-delete-button"
              aria-label="删除工具"
              title="删除工具"
              @click="handleDelete(tool)"
            />
          </div>
        </div>
        <div class="tool-card-info">
          <div class="tool-desc">{{ tool.description }}</div>
          <div class="tool-params" v-if="tool.params && tool.params.length">
            <span class="params-label">参数：</span>
            <span class="params-list">
              <span v-for="(p, i) in tool.params" :key="p.name" class="param-item">
                {{ p.name }}<span v-if="p.required" class="param-required">*</span>
                <span v-if="i < tool.params.length - 1" class="param-sep">、</span>
              </span>
            </span>
          </div>
        </div>
        <div class="tool-card-bottom">
          <div class="tool-tags">
            <el-tag
              v-for="tag in tool.tags"
              :key="tag"
              size="small"
              effect="plain"
              class="tool-tag"
            >
              {{ tag }}
            </el-tag>
          </div>
        </div>
      </div>
    </div>

    <!-- 添加工具对话框 -->
    <el-dialog
      v-model="showAddDialog"
      title="添加自定义工具"
      width="600px"
      :close-on-click-modal="false"
      destroy-on-close
    >
      <el-form
        ref="formRef"
        :model="form"
        :rules="rules"
        label-width="100px"
        label-position="top"
        size="small"
      >
        <el-form-item label="工具名称（英文标识）" prop="name">
          <el-input v-model="form.name" placeholder="例如: stock_analyzer" />
          <div class="form-tip">全局唯一，只能使用字母、数字、下划线</div>
        </el-form-item>
        <el-form-item label="显示名称（中文）" prop="display_name">
          <el-input v-model="form.display_name" placeholder="例如: 股票分析工具" />
        </el-form-item>
        <el-form-item label="功能描述" prop="description">
          <el-input
            v-model="form.description"
            type="textarea"
            :rows="3"
            placeholder="描述工具的功能，AI 会根据描述决定是否调用该工具"
          />
        </el-form-item>
        <el-form-item label="分类标签">
          <el-select
            v-model="form.tags"
            multiple
            allow-create
            filterable
            default-first-option
            placeholder="输入标签后回车"
            style="width: 100%"
          >
            <el-option
              v-for="tag in tagSuggestions"
              :key="tag"
              :label="tag"
              :value="tag"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="Webhook URL">
          <el-input v-model="form.webhook_url" placeholder="可选，工具执行时回调的 URL" />
          <div class="form-tip">留空时，AI 调用该工具会返回占位响应</div>
        </el-form-item>
        <el-form-item label="参数定义">
          <div class="param-list">
            <div
              v-for="(p, i) in form.parameters"
              :key="i"
              class="param-row"
            >
              <el-input v-model="p.name" placeholder="参数名" style="width:130px" />
              <el-select v-model="p.type" placeholder="类型" style="width:80px">
                <el-option label="string" value="string" />
                <el-option label="number" value="number" />
                <el-option label="integer" value="integer" />
                <el-option label="boolean" value="boolean" />
              </el-select>
              <el-input v-model="p.description" placeholder="参数描述" style="flex:1" />
              <el-checkbox v-model="p.required" label="必填" size="small" />
              <el-button type="danger" :icon="Delete" size="small" text @click="form.parameters.splice(i, 1)" />
            </div>
            <el-button size="small" @click="form.parameters.push({ name: '', type: 'string', description: '', required: false })">
              + 添加参数
            </el-button>
          </div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button size="small" @click="showAddDialog = false">取消</el-button>
        <el-button type="primary" size="small" :loading="submitting" @click="handleSubmit">确认添加</el-button>
      </template>
    </el-dialog>

    <!-- 上传工具对话框 -->
    <el-dialog
      v-model="showUploadDialog"
      title="上传 .md 文件创建工具"
      width="540px"
      :close-on-click-modal="false"
      destroy-on-close
    >
      <div class="upload-tip">
        <p>上传一个 Markdown 文件，文件头部用 <code>---</code> 包裹元数据：</p>
        <pre class="md-example">---
name: stock_analyzer
display_name: 股票分析工具
description: 分析股票行情数据
tags: 市场行情, 股票分析
webhook_url: https://api.example.com/stock
parameters:
  - name: stock_code
    type: string
    description: 股票代码，例如 600519
    required: true
  - name: days
    type: integer
    description: 分析天数
    required: false
---

## 功能说明
该工具可以查询股票的历史行情数据...</pre>
      </div>
      <el-upload
        drag
        accept=".md"
        :auto-upload="false"
        :show-file-list="true"
        :limit="1"
        ref="uploadRef"
        :on-change="onUploadFileChange"
        :on-remove="() => uploadFile = null"
      >
        <el-icon class="upload-icon" :size="32"><Upload /></el-icon>
        <div class="upload-text">将 .md 文件拖拽到此处，或点击选择文件</div>
      </el-upload>
      <div v-if="uploadFile" class="upload-preview">
        <div class="preview-label">待上传文件：</div>
        <div class="preview-name">{{ uploadFile.name }}</div>
        <div class="preview-size">({{ (uploadFile.size / 1024).toFixed(1) }} KB)</div>
      </div>
      <template #footer>
        <el-button size="small" @click="showUploadDialog = false">取消</el-button>
        <el-button
          type="success"
          size="small"
          :loading="uploading"
          :disabled="!uploadFile"
          @click="handleUpload"
        >
          解析并创建工具
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { Search, Delete, Upload } from '@element-plus/icons-vue'
import { getAllTools, createCustomTool, updateCustomTool, deleteTool, uploadToolByMd } from '../../api/admin.js'
import { ElMessage, ElMessageBox } from 'element-plus'

const loading = ref(false)
const submitting = ref(false)
const tools = ref([])
const keyword = ref('')
const filteredTools = ref([])
const showAddDialog = ref(false)
const formRef = ref(null)
const showUploadDialog = ref(false)
const uploading = ref(false)
const uploadFile = ref(null)
const uploadRef = ref(null)

const tagSuggestions = [
  '数据查询', '金融分析', '风险控制', '合规检查',
  '市场行情', '投资策略', '报表生成', '外部API',
]

const form = ref({
  name: '',
  display_name: '',
  description: '',
  tags: [],
  webhook_url: '',
  parameters: [],
})

const rules = {
  name: [{ required: true, message: '请输入工具名称', trigger: 'blur' }],
  display_name: [{ required: true, message: '请输入显示名称', trigger: 'blur' }],
  description: [{ required: true, message: '请输入功能描述', trigger: 'blur' }],
}

// 工具图标和分类映射
const TOOL_META = {
  get_fund_info: {
    icon: '📊',
    displayName: '基金信息查询',
    tags: ['基金查询', '投资方向', '风险等级', '基金类型'],
  },
  calculate_return: {
    icon: '🧮',
    displayName: '投资收益计算',
    tags: ['收益计算', '复利公式', '本金年化', '投资年限'],
  },
  analyze_risk: {
    icon: '⚠️',
    displayName: '基金风险分析',
    tags: ['风险评估', '最大回撤', '波动率', '夏普比率'],
  },
  knowledge_search: {
    icon: '📚',
    displayName: '知识库搜索',
    tags: ['语义检索', '向量搜索', '专业解答', 'RAG'],
  },
  risk_analysis: {
    icon: '👤',
    displayName: '个人风险画像',
    tags: ['风险偏好', '年龄评估', '配置建议', '投资期限'],
  },
  portfolio_analysis: {
    icon: '📈',
    displayName: '资产配置分析',
    tags: ['股债配置', '风险水平', '再平衡', '资产组合'],
  },
  query_financial_data: {
    icon: '💰',
    displayName: '财务数据查询',
    tags: ['资产查询', '持仓分析', '收支统计', '财务目标'],
  },
}

const builtinCount = computed(() => tools.value.filter(t => t.builtin).length)
const customCount = computed(() => tools.value.filter(t => !t.builtin).length)
const totalParams = computed(() => {
  return tools.value.reduce((sum, t) => {
    if (t.parameters && t.parameters.properties) {
      return sum + Object.keys(t.parameters.properties).length
    }
    return sum + (t.params?.length || 0)
  }, 0)
})

function doSearch() {
  const kw = keyword.value.trim().toLowerCase()
  if (!kw) {
    filteredTools.value = tools.value
    return
  }
  filteredTools.value = tools.value.filter(t => {
    const searchText = [
      t.name,
      t.displayName,
      t.description,
      ...(t.tags || []),
    ].join(' ').toLowerCase()
    return searchText.includes(kw)
  })
}

async function loadTools() {
  loading.value = true
  try {
    const { data } = await getAllTools()
    const d = data?.data || data || {}
    const rawTools = d.tools || []
    tools.value = rawTools.map(t => {
      const meta = TOOL_META[t.name]
      const params = t.parameters?.properties
        ? Object.entries(t.parameters.properties).map(([key, val]) => ({
            name: key,
            type: val.type || 'string',
            description: val.description || '',
            required: t.parameters.required?.includes(key) || false,
          }))
        : (t.params || [])
      return {
        ...t,
        icon: meta ? meta.icon : '🔧',
        displayName: meta ? meta.displayName : (t.display_name || t.displayName || t.name),
        tags: meta ? meta.tags : (t.tags || []),
        params,
      }
    })
    doSearch()
  } catch (e) {
    console.warn('Load tools failed:', e)
  } finally {
    loading.value = false
  }
}

async function handleSubmit() {
  if (!formRef.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return

  submitting.value = true
  try {
    await createCustomTool({
      name: form.value.name,
      display_name: form.value.display_name,
      description: form.value.description,
      tags: form.value.tags,
      webhook_url: form.value.webhook_url || undefined,
      parameters: form.value.parameters.filter(p => p.name.trim()),
    })
    ElMessage.success('工具添加成功')
    showAddDialog.value = false
    form.value = { name: '', display_name: '', description: '', tags: [], webhook_url: '', parameters: [] }
    await loadTools()
  } catch (e) {
    const msg = e?.response?.data?.detail || e?.message || '添加失败'
    ElMessage.error(msg)
  } finally {
    submitting.value = false
  }
}

function onUploadFileChange(file) {
  uploadFile.value = file.raw || file
}

async function handleUpload() {
  if (!uploadFile.value) {
    ElMessage.warning('请先选择文件')
    return
  }
  uploading.value = true
  try {
    const { data } = await uploadToolByMd(uploadFile.value)
    ElMessage.success(`工具创建成功：${data?.data?.display_name || data?.display_name || ''}`)
    showUploadDialog.value = false
    uploadFile.value = null
    // 清除上传组件状态
    if (uploadRef.value) {
      uploadRef.value.clearFiles()
    }
    await loadTools()
  } catch (e) {
    const msg = e?.response?.data?.detail || e?.message || '上传失败'
    ElMessage.error(msg)
  } finally {
    uploading.value = false
  }
}

function handleDelete(tool) {
  ElMessageBox.confirm(
    `确定要删除${tool.builtin ? '内置' : '自定义'}工具「${tool.displayName}」吗？删除后该 Tool 将不再出现在管理列表，也不会被 Agent 使用。`,
    '删除确认',
    { confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning' }
  ).then(async () => {
    try {
      await deleteTool(tool.name)
      ElMessage.success('删除成功')
      await loadTools()
    } catch (e) {
      const msg = e?.response?.data?.detail || e?.message || '删除失败'
      ElMessage.error(msg)
    }
  }).catch(() => {})
}

async function handleToggleStatus(tool) {
  if (tool.builtin) {
    ElMessage.info('内置工具不支持禁用')
    return
  }
  const newStatus = tool.enabled !== false ? 'disabled' : 'active'
  try {
    await updateCustomTool(tool.name, { status: newStatus })
    ElMessage.success(newStatus === 'disabled' ? '工具已禁用' : '工具已启用')
    await loadTools()
  } catch (e) {
    const msg = e?.response?.data?.detail || e?.message || '操作失败'
    ElMessage.error(msg)
  }
}

onMounted(loadTools)
</script>

<style scoped>
.admin-tools {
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

/* 统计卡片 */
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
.stat-info .stat-value { color: #3B82F6; }

/* 工具卡片网格 */
.tools-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  grid-auto-rows: 180px;
  gap: 16px;
  overflow-y: auto;
  padding: 4px 2px 10px;
}
.empty-state {
  grid-column: 1 / -1;
  text-align: center;
  padding: 60px 0;
  color: #909399;
  font-size: 14px;
}

/* 单个工具卡片 */
.tool-card {
  background: #FFFFFF;
  border: 1px solid #EEF0F2;
  border-radius: 18px;
  padding: 16px 20px;
  display: flex;
  flex-direction: column;
  transition: box-shadow 0.2s ease, border-color 0.2s ease, transform 0.2s ease;
  height: 180px;
  min-height: 180px;
  box-sizing: border-box;
  position: relative;
  overflow: hidden;
  box-shadow: 0 2px 8px rgba(31, 41, 55, 0.04);
}
.tool-card:hover {
  box-shadow: 0 8px 22px rgba(31, 41, 55, 0.09);
  border-color: #E4E7EB;
  transform: translateY(-1px);
}

.tool-card-header {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  margin-bottom: 12px;
}
.tool-avatar {
  width: 42px;
  height: 42px;
  border-radius: 50%;
  background: #F4F5F6;
  border: 2px solid #F0F1F2;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 22px;
  flex-shrink: 0;
  line-height: 1;
}
.tool-heading {
  flex: 1;
  min-width: 0;
  padding-top: 1px;
}
.tool-title {
  font-size: 16px;
  font-weight: 700;
  color: #1F2937;
  line-height: 1.25;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.tool-subtitle {
  font-size: 11px;
  color: #6B7280;
  font-family: 'SF Mono', 'Consolas', monospace;
  margin-top: 4px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.tool-actions {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
  min-height: 24px;
}
.tool-status-tag {
  flex-shrink: 0;
  font-size: 11px;
}
.tool-status-tag.clickable {
  cursor: pointer;
}
.tool-delete-button {
  width: 24px;
  height: 24px;
  padding: 0;
  opacity: 0;
  transition: opacity 0.2s ease;
}
.tool-card:hover .tool-delete-button,
.tool-card:focus-within .tool-delete-button {
  opacity: 1;
}

.tool-card-info {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}
.tool-desc {
  font-size: 12px;
  color: #4B5563;
  line-height: 1.5;
  margin: 0;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.tool-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 0;
  min-height: 24px;
  max-height: 28px;
  overflow: hidden;
  flex-shrink: 0;
}
.tool-tag {
  font-size: 10px;
  border-radius: 4px;
  padding: 3px 9px;
  border: none;
  background: #F1F2F3;
  color: #6B7280;
}

.tool-params {
  font-size: 12px;
  color: #9CA3AF;
  margin-top: 4px;
  line-height: 1.3;
  min-height: 16px;
  max-height: 16px;
  overflow: hidden;
  flex-shrink: 0;
}
.params-label {
  color: #9CA3AF;
}
.params-list {
  color: #6B7280;
}
.param-item {
  font-family: 'SF Mono', 'Consolas', monospace;
  font-size: 11px;
  overflow-wrap: anywhere;
}
.param-required {
  color: #EF4444;
  margin-left: 1px;
}
.param-sep {
  color: #D1D5DB;
}

.tool-card-bottom {
  flex-shrink: 0;
  min-height: 24px;
  display: flex;
  align-items: flex-end;
  margin-top: auto;
}

/* 对话框表单 */
.form-tip {
  font-size: 11px;
  color: #9CA3AF;
  margin-top: 4px;
  line-height: 1.4;
}
.param-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  width: 100%;
}
.param-row {
  display: flex;
  align-items: center;
  gap: 6px;
}

/* 上传工具对话框 */
.upload-tip {
  margin-bottom: 16px;
}
.upload-tip p {
  font-size: 13px;
  color: #6B7280;
  margin: 0 0 8px 0;
  line-height: 1.5;
}
.upload-tip code {
  background: #F3F4F6;
  padding: 1px 6px;
  border-radius: 3px;
  font-size: 12px;
  color: #E74C3C;
}
.md-example {
  background: #F9FAFB;
  border: 1px solid #E5E7EB;
  border-radius: 6px;
  padding: 12px;
  font-size: 12px;
  line-height: 1.5;
  color: #374151;
  overflow-x: auto;
  white-space: pre;
  margin: 0;
}
.upload-icon {
  margin-bottom: 8px;
  color: #909399;
}
.upload-text {
  font-size: 13px;
  color: #909399;
}
.upload-preview {
  margin-top: 12px;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  background: #F0F9FF;
  border: 1px solid #BAE6FD;
  border-radius: 6px;
}
.preview-label {
  font-size: 12px;
  color: #6B7280;
}
.preview-name {
  font-size: 13px;
  font-weight: 600;
  color: #1F2937;
}
.preview-size {
  font-size: 11px;
  color: #9CA3AF;
}
</style>
