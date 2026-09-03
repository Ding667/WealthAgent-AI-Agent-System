<template>
  <div class="tools-page">
    <!-- 顶部操作栏 -->
    <section class="page-head">
      <div>
        <p class="eyebrow">MY TOOLS</p>
        <h1>我的工具</h1>
        <p class="sub">添加自定义工具（Webhook），让 AI 顾问在对话中调用它。内置工具可切换启停，自定义工具支持完整编辑。</p>
      </div>
      <el-button type="primary" size="large" @click="openCreate">
        <el-icon><Plus /></el-icon>&nbsp;添加工具
      </el-button>
    </section>

    <!-- 工具列表 -->
    <el-card ref="cardRef" shadow="never" class="list-card">
      <template #header>
        <div class="card-head">
          <span class="card-title">工具列表（{{ tools.length }}）</span>
          <el-button size="small" :icon="RefreshRight" @click="fetchTools" :loading="loading">刷新</el-button>
        </div>
      </template>

      <el-table :data="tools" stripe v-loading="loading" :height="tableHeight" empty-text="暂无工具">
        <el-table-column prop="name" label="名称" width="200">
          <template #default="{ row }">
            <code class="tool-name">{{ row.name }}</code>
          </template>
        </el-table-column>
        <el-table-column prop="display_name" label="显示名" min-width="160" show-overflow-tooltip />
        <el-table-column prop="description" label="描述" min-width="320" show-overflow-tooltip />
        <el-table-column label="类型" width="90">
          <template #default="{ row }">
            <el-tag :type="row.builtin ? 'info' : 'warning'" size="small">{{ row.builtin ? '内置' : '自定义' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="参数" width="70" align="center">
          <template #default="{ row }">{{ (row.params || row.parameters || []).length }}</template>
        </el-table-column>
        <el-table-column label="启用" width="80" align="center">
          <template #default="{ row }">
            <el-switch
              :model-value="row.status === 'active'"
              @change="(v) => toggleStatus(row, v)"
            />
          </template>
        </el-table-column>
        <el-table-column label="操作" width="140" fixed="right">
          <template #default="{ row }">
            <el-button v-if="!row.builtin" type="primary" link size="small" @click="openEdit(row)">编辑</el-button>
            <el-popconfirm title="确认删除该工具？" confirm-button-text="删除" cancel-button-text="取消" @confirm="doDelete(row)">
              <template #reference>
                <el-button type="danger" link size="small">删除</el-button>
              </template>
            </el-popconfirm>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- 添加/编辑弹窗 -->
    <el-dialog
      v-model="dialogVisible"
      :title="editing ? '编辑工具' : '添加工具'"
      width="640px"
      destroy-on-close
      @closed="resetForm"
    >
      <el-form :model="form" label-position="top">
        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="工具名称（英文，唯一）" required>
              <el-input v-model="form.name" :disabled="editing" placeholder="例如：my_stock_tool" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="显示名称" required>
              <el-input v-model="form.display_name" placeholder="例如：股票查询" />
            </el-form-item>
          </el-col>
        </el-row>

        <el-form-item label="描述（AI 调用时参考）" required>
          <el-input v-model="form.description" type="textarea" :rows="2" placeholder="说明这个工具的用途，AI 会在合适的时机调用它" />
        </el-form-item>

        <el-form-item label="Webhook 地址（可选）">
          <el-input v-model="form.webhook_url" placeholder="https://your-api.example.com/tool" />
        </el-form-item>

        <el-form-item label="参数定义">
          <div class="param-list">
            <div v-for="(p, i) in form.parameters" :key="i" class="param-row">
              <el-input v-model="p.name" placeholder="参数名" style="width: 150px" />
              <el-select v-model="p.type" style="width: 110px">
                <el-option v-for="t in paramTypes" :key="t" :label="t" :value="t" />
              </el-select>
              <el-input v-model="p.description" placeholder="描述" style="flex: 1" />
              <el-checkbox v-model="p.required">必填</el-checkbox>
              <el-button text type="danger" :icon="Delete" @click="form.parameters.splice(i, 1)" />
            </div>
            <el-button size="small" text type="primary" :icon="Plus" @click="addParam">添加参数</el-button>
          </div>
        </el-form-item>

        <el-form-item label="标签（可选，逗号分隔）">
          <el-input v-model="form.tagsText" placeholder="例如：股票, 查询" />
        </el-form-item>
      </el-form>

      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="doSave">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, nextTick, onMounted, onUnmounted } from 'vue'
import { ElMessage } from 'element-plus'
import { Plus, RefreshRight, Delete } from '@element-plus/icons-vue'
import { getMyTools, createMyTool, updateMyTool, deleteMyTool } from '../api/finance'

const paramTypes = ['string', 'number', 'integer', 'boolean']

const loading = ref(false)
const saving = ref(false)
const tools = ref([])
const dialogVisible = ref(false)
const editing = ref(false)
const editingName = ref('')
const cardRef = ref(null)
const tableHeight = ref(240)

/** 表格高度 = 卡片内容区剩余高度（工具多时表格内部滚动，页面保持完整） */
function updateTableHeight() {
  const card = cardRef.value?.$el
  if (!card) return
  const body = card.querySelector('.el-card__body')
  if (!body) return
  const r = body.getBoundingClientRect()
  tableHeight.value = Math.max(140, Math.floor(r.height - 40))
}

const emptyForm = () => ({
  name: '',
  display_name: '',
  description: '',
  webhook_url: '',
  parameters: [],
  tagsText: '',
})
const form = reactive(emptyForm())

function addParam() {
  form.parameters.push({ name: '', type: 'string', description: '', required: false })
}

function resetForm() {
  Object.assign(form, emptyForm())
  editing.value = false
  editingName.value = ''
}

async function fetchTools() {
  loading.value = true
  try {
    const res = await getMyTools()
    const body = res.data || {}
    tools.value = body.data?.tools || body.tools || []
  } catch (e) {
    ElMessage.error('工具加载失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    loading.value = false
    await nextTick()
    updateTableHeight()
  }
}

function openCreate() {
  resetForm()
  addParam()
  dialogVisible.value = true
}

function openEdit(row) {
  resetForm()
  editing.value = true
  editingName.value = row.name
  form.name = row.name
  form.display_name = row.display_name || row.name
  form.description = row.description || ''
  form.webhook_url = row.webhook_configured ? (row.webhook_url || '') : ''
  form.parameters = (row.params || row.parameters || []).map(p => ({
    name: p.name, type: p.type || 'string', description: p.description || '', required: !!p.required,
  }))
  form.tagsText = (row.tags || []).join(', ')
  dialogVisible.value = true
}

function buildPayload() {
  const payload = {
    display_name: form.display_name.trim(),
    description: form.description.trim(),
    webhook_url: form.webhook_url.trim(),
    parameters: form.parameters
      .filter(p => p.name.trim())
      .map(p => ({ name: p.name.trim(), type: p.type, description: p.description, required: !!p.required })),
    tags: form.tagsText.split(/[,，]/).map(s => s.trim()).filter(Boolean),
  }
  if (!editing.value) payload.name = form.name.trim()
  return payload
}

async function doSave() {
  if (!editing.value && !form.name.trim()) { ElMessage.warning('请填写工具名称'); return }
  if (!form.display_name.trim() || !form.description.trim()) { ElMessage.warning('请填写显示名称和描述'); return }
  saving.value = true
  try {
    const payload = buildPayload()
    if (editing.value) {
      await updateMyTool(editingName.value, payload)
      ElMessage.success('已更新')
    } else {
      await createMyTool(payload)
      ElMessage.success('已创建')
    }
    dialogVisible.value = false
    await fetchTools()
  } catch (e) {
    ElMessage.error('保存失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    saving.value = false
  }
}

async function toggleStatus(row, enabled) {
  const status = enabled ? 'active' : 'disabled'
  try {
    await updateMyTool(row.name, { status })
    row.status = status
    ElMessage.success(enabled ? '已启用' : '已停用')
  } catch (e) {
    ElMessage.error('操作失败: ' + (e.response?.data?.detail || e.message))
  }
}

async function doDelete(row) {
  try {
    await deleteMyTool(row.name)
    ElMessage.success('已删除')
    await fetchTools()
  } catch (e) {
    ElMessage.error('删除失败: ' + (e.response?.data?.detail || e.message))
  }
}

onMounted(() => {
  fetchTools()
  window.addEventListener('resize', updateTableHeight)
})

onUnmounted(() => {
  window.removeEventListener('resize', updateTableHeight)
})
</script>

<style scoped>
.tools-page { width: 100%; height: 100%; display: flex; flex-direction: column; }
.page-head { display: flex; justify-content: space-between; align-items: flex-end; gap: 24px; margin-bottom: 20px; flex-shrink: 0; }
.eyebrow { font-size: 12px; letter-spacing: 2px; color: #C9A961; margin: 0 0 6px; }
h1 { font-size: 24px; margin: 0 0 6px; color: #1A1A2E; }
.sub { color: #8B8378; margin: 0; font-size: 14px; max-width: 640px; line-height: 1.7; }

.card-head { display: flex; justify-content: space-between; align-items: center; }
.card-title { font-weight: 600; color: #303133; }
.list-card { flex: 1; min-height: 0; display: flex; flex-direction: column; }
.list-card :deep(.el-card__body) { flex: 1; min-height: 0; overflow: hidden; }
.tool-name { font-family: 'SF Mono', Consolas, monospace; font-size: 12px; color: #8a6d1f; background: #fdf6e3; padding: 2px 6px; border-radius: 4px; }

.param-list { width: 100%; display: flex; flex-direction: column; gap: 8px; }
.param-row { display: flex; gap: 8px; align-items: center; width: 100%; }

@media (max-width: 700px) { .page-head { flex-direction: column; align-items: flex-start; } }
</style>
