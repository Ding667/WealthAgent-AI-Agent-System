<template>
  <div class="memory-page">
    <!-- 顶部说明 -->
    <section class="page-head">
      <div>
        <p class="eyebrow">AI MEMORY</p>
        <h1>AI 记忆管理</h1>
        <p class="sub">这里是顾问从对话中记住的关于你的信息。你可以查看、补充或删除，让顾问更懂你。</p>
      </div>
    </section>

    <!-- 添加记忆 -->
    <el-card shadow="never" class="add-card">
      <template #header>
        <span class="card-title">补充一条记忆</span>
      </template>
      <div class="add-form">
        <el-input
          v-model="form.content"
          placeholder="例如：我的风险偏好偏稳健，希望保留 6 个月应急金"
          clearable
          @keyup.enter="doAdd"
        />
        <el-select v-model="form.type" style="width: 140px" placeholder="类型">
          <el-option v-for="(t, k) in typeMap" :key="k" :label="t" :value="k" />
        </el-select>
        <el-button type="primary" :loading="adding" @click="doAdd">添加</el-button>
      </div>
    </el-card>

    <!-- 记忆卡片墙 -->
    <el-card shadow="never" class="list-card">
      <template #header>
        <div class="card-head">
          <span class="card-title">已记住的信息（{{ memories.length }}）</span>
          <el-button size="small" :icon="RefreshRight" @click="fetchMemories" :loading="loading">刷新</el-button>
        </div>
      </template>

      <div v-loading="loading" class="memory-scroll">
        <el-empty v-if="!memories.length" description="顾问还没有记住关于你的信息，去对话或手动补充一条吧" />
        <el-row v-else :gutter="16">
          <el-col :xs="24" :sm="12" :lg="8" v-for="m in memories" :key="m.id">
            <div class="memory-card">
              <div class="memory-tag" :style="{ background: tagColor(m.memory_type) }">
                {{ typeLabel(m.memory_type) }}
              </div>
              <div class="memory-content">{{ m.content }}</div>
              <div class="memory-foot">
                <span class="memory-time">{{ fmtDate(m.created_at) }}</span>
                <el-popconfirm title="确认删除这条记忆？" confirm-button-text="删除" cancel-button-text="取消" @confirm="doDelete(m.id)">
                  <template #reference>
                    <el-button type="danger" link size="small" :icon="Delete">删除</el-button>
                  </template>
                </el-popconfirm>
              </div>
            </div>
          </el-col>
        </el-row>
      </div>
    </el-card>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { RefreshRight, Delete } from '@element-plus/icons-vue'
import { getMemories, createMemory, deleteMemory } from '../api/finance'

const loading = ref(false)
const adding = ref(false)
const memories = ref([])
const form = reactive({ content: '', type: 'general' })

const typeMap = {
  name: '姓名',
  hobby: '爱好',
  profession: '职业',
  preference: '偏好',
  general: '其他',
}

const typeColors = {
  name: '#e6f4ea',
  hobby: '#e8f0fe',
  profession: '#fdf1dc',
  preference: '#f3e8fd',
  general: '#f1f3f5',
}

function typeLabel(t) { return typeMap[t] || t || '其他' }
function tagColor(t) { return typeColors[t] || typeColors.general }

function fmtDate(d) {
  if (!d) return '--'
  return new Date(d).toLocaleString('zh-CN')
}

async function fetchMemories() {
  loading.value = true
  try {
    const res = await getMemories()
    const body = res.data || {}
    memories.value = Array.isArray(body.data) ? body.data : []
  } catch (e) {
    ElMessage.error('记忆加载失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    loading.value = false
  }
}

async function doAdd() {
  const content = form.content.trim()
  if (!content) { ElMessage.warning('请输入记忆内容'); return }
  adding.value = true
  try {
    await createMemory(content, form.type)
    ElMessage.success('已添加')
    form.content = ''
    await fetchMemories()
  } catch (e) {
    ElMessage.error('添加失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    adding.value = false
  }
}

async function doDelete(id) {
  try {
    await deleteMemory(id)
    ElMessage.success('已删除')
    await fetchMemories()
  } catch (e) {
    ElMessage.error('删除失败: ' + (e.response?.data?.detail || e.message))
  }
}

onMounted(fetchMemories)
</script>

<style scoped>
.memory-page { width: 100%; height: 100%; display: flex; flex-direction: column; }
.page-head { margin-bottom: 20px; flex-shrink: 0; }
.eyebrow { font-size: 12px; letter-spacing: 2px; color: #C9A961; margin: 0 0 6px; }
h1 { font-size: 24px; margin: 0 0 6px; color: #1A1A2E; }
.sub { color: #8B8378; margin: 0; font-size: 14px; max-width: 640px; line-height: 1.7; }

.add-card { margin-bottom: 20px; flex-shrink: 0; }
.card-title { font-weight: 600; color: #303133; }
.add-form { display: flex; gap: 12px; }
.add-form .el-input { flex: 1; }

.card-head { display: flex; justify-content: space-between; align-items: center; }

.list-card { flex: 1; min-height: 0; display: flex; flex-direction: column; }
.list-card :deep(.el-card__body) { flex: 1; min-height: 0; display: flex; flex-direction: column; overflow: hidden; }
.memory-scroll { flex: 1; min-height: 0; overflow-y: auto; overflow-x: hidden; position: relative; padding-right: 6px; margin-right: -6px; }

.memory-card {
  border: 1px solid #eceef1; border-radius: 10px; padding: 16px; margin-bottom: 16px;
  background: #fff; transition: box-shadow 0.2s; height: 160px; display: flex; flex-direction: column;
}
.memory-card:hover { box-shadow: 0 4px 16px rgba(0,0,0,0.06); }
.memory-tag {
  display: inline-block; align-self: flex-start; font-size: 12px; border-radius: 6px;
  padding: 2px 10px; color: #6b5b1f; margin-bottom: 10px; font-weight: 500;
}
.memory-content { flex: 1; font-size: 14px; color: #303133; line-height: 1.7; overflow: hidden; }
.memory-foot { display: flex; justify-content: space-between; align-items: center; margin-top: 10px; }
.memory-time { font-size: 12px; color: #c0c4cc; }
</style>
