<template>
  <div class="admin-users">
    <!-- 页面头部 -->
    <div class="page-header">
      <h2 class="page-title">用户管理</h2>
      <div class="header-actions">
        <el-input
          v-model="keyword"
          placeholder="搜索用户名"
          clearable
          size="default"
          style="width: 320px"
          @clear="fetchUsers"
          @keyup.enter="fetchUsers"
        >
          <template #prefix><el-icon><Search /></el-icon></template>
        </el-input>
        <el-button type="primary" size="small" @click="showAddDialog = true">
          <el-icon><Plus /></el-icon>添加用户
        </el-button>
      </div>
    </div>

    <!-- 用户列表 -->
    <el-card shadow="hover" class="list-card">
      <el-table
        :data="users"
        stripe
        v-loading="loading"
        height="100%"
        empty-text="暂无用户"
        style="cursor: default"
      >
        <el-table-column type="index" label="ID" width="80" :index="(idx) => (page - 1) * pageSize + idx + 1" />
        <el-table-column prop="username" label="用户名" min-width="120" />
        <el-table-column label="角色" min-width="100">
          <template #default="{ row }">
            <el-tag :type="isAdminUser(row) ? 'warning' : 'info'" size="small">
              {{ isAdminUser(row) ? '管理员' : '普通用户' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="注册时间" min-width="150">
          <template #default="{ row }">{{ fmtDate(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="最后活跃" min-width="150">
          <template #default="{ row }">
            <span :class="{ inactive: !row.last_active_time }">
              {{ row.last_active_time ? timeAgo(row.last_active_time) : '从未活跃' }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="操作" min-width="200">
          <template #default="{ row }">
            <el-button type="primary" link size="small" @click.stop="openDetail(row)">查看</el-button>
            <el-button type="success" link size="small" @click.stop="openEdit(row)">编辑</el-button>
            <el-button
              v-if="!isAdminUser(row)"
              type="primary" link size="small"
              @click.stop="setRole(row, 'admin')"
            >设为管理员</el-button>
            <el-button
              v-if="isAdminUser(row) && row.id !== currentUserId"
              type="warning" link size="small"
              @click.stop="setRole(row, 'user')"
            >取消管理员</el-button>
            <el-popconfirm
              v-if="row.id !== currentUserId"
              title="确认删除该用户？"
              confirm-button-text="确认"
              cancel-button-text="取消"
              @confirm="handleDeleteUser(row.id)"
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
          @current-change="fetchUsers"
        >
          <span class="page-indicator">{{ page }} / {{ Math.ceil(total / pageSize) || 1 }}</span>
        </el-pagination>
      </div>
    </el-card>

    <!-- 添加用户对话框 -->
    <el-dialog v-model="showAddDialog" title="添加用户" width="420px" destroy-on-close>
      <el-form :model="addForm" label-width="80px" size="small">
        <el-form-item label="用户名" required>
          <el-input v-model="addForm.username" placeholder="至少3位" />
        </el-form-item>
        <el-form-item label="密码" required>
          <el-input v-model="addForm.password" type="password" placeholder="至少6位" show-password />
        </el-form-item>
        <el-form-item label="角色">
          <el-radio-group v-model="addForm.role">
            <el-radio value="user">普通用户</el-radio>
            <el-radio value="admin">管理员</el-radio>
          </el-radio-group>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button size="small" @click="showAddDialog = false">取消</el-button>
        <el-button type="primary" size="small" :loading="addLoading" @click="handleAddUser">确认添加</el-button>
      </template>
    </el-dialog>

    <!-- 编辑用户对话框 -->
    <el-dialog v-model="showEditDialog" title="编辑用户" width="420px" destroy-on-close>
      <el-form :model="editForm" label-width="80px" size="small">
        <el-form-item label="用户名">
          <el-input v-model="editForm.username" placeholder="留空不修改" />
        </el-form-item>
        <el-form-item label="新密码">
          <el-input v-model="editForm.password" type="password" placeholder="留空不修改" show-password />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button size="small" @click="showEditDialog = false">取消</el-button>
        <el-button type="primary" size="small" :loading="editLoading" @click="handleEditUser">保存修改</el-button>
      </template>
    </el-dialog>

    <!-- 用户详情抽屉 -->
    <el-drawer
      v-model="showDetail"
      :title="detailUser?.username || '用户详情'"
      size="600px"
      destroy-on-close
    >
      <template v-if="detailLoading">
        <div class="detail-loading">加载中...</div>
      </template>
      <template v-else-if="detailData">
        <el-tabs v-model="detailTab" class="detail-tabs">
          <!-- 用户信息 -->
          <el-tab-pane label="基本信息" name="info">
            <div class="info-card">
              <div class="info-row"><span class="info-label">ID</span><span>{{ detailData.user.id }}</span></div>
              <div class="info-row"><span class="info-label">用户名</span><span>{{ detailData.user.username }}</span></div>
              <div class="info-row"><span class="info-label">角色</span>
                <el-tag :type="detailData.user.roles?.includes('admin') ? 'warning' : 'info'" size="small">
                  {{ detailData.user.roles?.includes('admin') ? '管理员' : '普通用户' }}
                </el-tag>
              </div>
              <div class="info-row"><span class="info-label">注册时间</span><span>{{ fmtDate(detailData.user.created_at) }}</span></div>
              <div class="info-row"><span class="info-label">最后活跃</span><span>{{ detailData.user.last_active_time ? timeAgo(detailData.user.last_active_time) : '从未活跃' }}</span></div>
              <div class="info-row"><span class="info-label">租户 ID</span><span>{{ detailData.user.tenant_id || '未分配' }}</span></div>
            </div>
            <div class="profile-grid">
              <div class="profile-item">
                <span class="profile-value">{{ detailData.profile?.memories_count || 0 }}</span>
                <span class="profile-label">记忆数</span>
              </div>
              <div class="profile-item">
                <span class="profile-value">{{ detailData.profile?.documents_count || 0 }}</span>
                <span class="profile-label">文档数</span>
              </div>
              <div class="profile-item">
                <span class="profile-value">{{ detailData.profile?.traces_count || 0 }}</span>
                <span class="profile-label">追踪数</span>
              </div>
              <div class="profile-item">
                <span class="profile-value">{{ detailData.total_sessions || 0 }}</span>
                <span class="profile-label">对话数</span>
              </div>
            </div>
          </el-tab-pane>

          <!-- Token 用量 -->
          <el-tab-pane label="Token 用量" name="tokens">
            <div class="token-grid">
              <div class="token-item">
                <span class="token-value">{{ formatTokens(detailData.token_usage?.today || 0) }}</span>
                <span class="token-label">今日消耗</span>
              </div>
              <div class="token-item">
                <span class="token-value">{{ formatTokens(detailData.token_usage?.this_month || 0) }}</span>
                <span class="token-label">本月消耗</span>
              </div>
              <div class="token-item">
                <span class="token-value highlight">{{ formatTokens(detailData.token_usage?.total || 0) }}</span>
                <span class="token-label">累计消耗</span>
              </div>
            </div>
          </el-tab-pane>

          <!-- 近期聊天记录 -->
          <el-tab-pane label="近期聊天" name="chats">
            <div v-if="!detailData.recent_chats?.length" class="empty-state">暂无聊天记录</div>
            <div v-for="s in detailData.recent_chats" :key="s.session_id" class="chat-session">
              <div class="chat-session-header">
                <span class="chat-session-title">{{ s.title }}</span>
                <span class="chat-session-time">{{ fmtDate(s.created_at) }}</span>
              </div>
              <div class="chat-messages">
                <div v-for="(m, i) in s.messages.slice(0, 6)" :key="i" class="chat-msg" :class="m.role">
                  <span class="chat-role">{{ m.role === 'user' ? '用户' : '助手' }}</span>
                  <span class="chat-content">{{ m.content }}</span>
                </div>
                <div v-if="s.messages.length > 6" class="chat-more">还有 {{ s.messages.length - 6 }} 条消息...</div>
              </div>
            </div>
          </el-tab-pane>
        </el-tabs>
      </template>
    </el-drawer>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { Search, Plus } from '@element-plus/icons-vue'
import { getUsers, updateUserRole, deleteUser, createUser, updateUser, getUserDetail } from '../../api/admin.js'

const loading = ref(false)
const users = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const keyword = ref('')
const currentUserId = ref(0)

try {
  const u = JSON.parse(localStorage.getItem('wealthagent_user') || '{}')
  currentUserId.value = u.id || 0
} catch {}

// 添加用户
const showAddDialog = ref(false)
const addLoading = ref(false)
const addForm = ref({ username: '', password: '', role: 'user' })

// 编辑用户
const showEditDialog = ref(false)
const editLoading = ref(false)
const editForm = ref({ username: '', password: '' })
const editUserId = ref(0)

// 用户详情
const showDetail = ref(false)
const detailLoading = ref(false)
const detailUser = ref(null)
const detailData = ref(null)
const detailTab = ref('info')

function isAdminUser(row) {
  const roles = [].concat(row.roles || [])
  return roles.some(r => ['admin', 'manager', 'administrator'].includes(r))
}

function fmtDate(d) {
  if (!d) return '--'
  return new Date(d).toLocaleString('zh-CN')
}

function timeAgo(t) {
  if (!t) return '从未活跃'
  const now = Date.now()
  const diff = now - new Date(t).getTime()
  const minutes = Math.floor(diff / 60000)
  if (minutes < 1) return '刚刚'
  if (minutes < 60) return `${minutes} 分钟前`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours} 小时前`
  const days = Math.floor(hours / 24)
  if (days < 30) return `${days} 天前`
  return fmtDate(t)
}

function formatTokens(n) {
  if (!n) return '0'
  if (n >= 1000000) return (n / 1000000).toFixed(1) + 'M'
  if (n >= 1000) return (n / 1000).toFixed(1) + 'K'
  return String(n)
}

async function fetchUsers() {
  loading.value = true
  try {
    const { data } = await getUsers({ page: page.value, page_size: pageSize.value, keyword: keyword.value })
    const d = data?.data || data || {}
    users.value = d.users || []
    total.value = d.total || 0
  } catch (e) {
    ElMessage.error('加载用户列表失败')
  } finally {
    loading.value = false
  }
}

async function setRole(row, role) {
  try {
    await updateUserRole(row.id, role)
    ElMessage.success(`已${role === 'admin' ? '设为管理员' : '取消管理员'}`)
    await fetchUsers()
  } catch (e) {
    ElMessage.error('操作失败: ' + (e.response?.data?.detail || e.message))
  }
}

async function handleDeleteUser(id) {
  try {
    await deleteUser(id)
    ElMessage.success('已删除')
    await fetchUsers()
  } catch (e) {
    ElMessage.error('删除失败: ' + (e.response?.data?.detail || e.message))
  }
}

async function handleAddUser() {
  if (!addForm.value.username || !addForm.value.password) {
    ElMessage.warning('请填写用户名和密码')
    return
  }
  addLoading.value = true
  try {
    await createUser(addForm.value)
    ElMessage.success('用户创建成功')
    showAddDialog.value = false
    addForm.value = { username: '', password: '', role: 'user' }
    await fetchUsers()
  } catch (e) {
    ElMessage.error('创建失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    addLoading.value = false
  }
}

function openEdit(row) {
  editUserId.value = row.id
  editForm.value = { username: '', password: '' }
  showEditDialog.value = true
}

async function handleEditUser() {
  if (!editForm.value.username && !editForm.value.password) {
    ElMessage.warning('请填写要修改的字段')
    return
  }
  editLoading.value = true
  try {
    await updateUser(editUserId.value, editForm.value)
    ElMessage.success('用户信息已更新')
    showEditDialog.value = false
    await fetchUsers()
  } catch (e) {
    ElMessage.error('更新失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    editLoading.value = false
  }
}

async function openDetail(row) {
  detailUser.value = row
  detailData.value = null
  detailTab.value = 'info'
  showDetail.value = true
  detailLoading.value = true
  try {
    const { data } = await getUserDetail(row.id)
    detailData.value = data?.data || data || {}
  } catch (e) {
    ElMessage.error('加载用户详情失败')
  } finally {
    detailLoading.value = false
  }
}

onMounted(fetchUsers)
</script>

<style scoped>
.admin-users { height: 100%; display: flex; flex-direction: column; }
.page-header { flex-shrink: 0; display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; flex-wrap: wrap; gap: 8px; }
.page-title { font-size: 20px; font-weight: 700; color: #1A1D2E; margin: 0; }
.header-actions { display: flex; align-items: center; gap: 8px; }
.list-card { flex: 1; display: flex; flex-direction: column; overflow: hidden; border-radius: 8px; }
.list-card :deep(.el-card__body) { flex: 1; display: flex; flex-direction: column; padding: 12px; overflow: hidden; }
.list-card :deep(.el-card__body > .el-table) { flex: 1; }
.list-card :deep(.el-table .el-table__body td) { padding: 10px 0; }
.list-card :deep(.el-table .el-table__body tr) { height: 45px; }
.list-card :deep(.el-table__header th) { padding: 8px 0; }
.list-card :deep(.el-table .el-table__body-wrapper) { overflow-y: auto; }
.pagination-wrap { flex-shrink: 0; display: flex; justify-content: center; align-items: center; padding-top: 10px; padding-bottom: 0; }
.pagination-wrap :deep(.el-pagination .btn-prev),
.pagination-wrap :deep(.el-pagination .btn-next) { cursor: pointer; }
.page-indicator { font-size: 13px; color: #606266; padding: 0 8px; white-space: nowrap; }
.inactive { color: #C0C4CC; }

/* 用户详情 */
.detail-loading { text-align: center; padding: 40px; color: #909399; }
.detail-tabs { min-height: 400px; }
.info-card { background: #F8F9FA; border-radius: 8px; padding: 16px; margin-bottom: 16px; }
.info-row { display: flex; align-items: center; padding: 8px 0; border-bottom: 1px solid #ECEEF1; gap: 16px; }
.info-row:last-child { border-bottom: none; }
.info-label { width: 80px; font-size: 13px; color: #909399; flex-shrink: 0; }
.profile-grid { display: grid; grid-template-columns: 1fr 1fr 1fr 1fr; gap: 12px; }
.profile-item { background: #F8F9FA; border-radius: 8px; padding: 16px 8px; text-align: center; }
.profile-value { font-size: 22px; font-weight: 700; color: #1B3A4B; display: block; }
.profile-label { font-size: 12px; color: #909399; margin-top: 4px; display: block; }

/* Token 用量 */
.token-grid { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 16px; }
.token-item { background: #F8F9FA; border-radius: 8px; padding: 24px 12px; text-align: center; }
.token-value { font-size: 24px; font-weight: 700; color: #1B3A4B; display: block; }
.token-value.highlight { color: #F4A460; }
.token-label { font-size: 12px; color: #909399; margin-top: 6px; display: block; }

/* 聊天记录 */
.chat-session { margin-bottom: 16px; border: 1px solid #ECEEF1; border-radius: 8px; overflow: hidden; }
.chat-session-header { display: flex; justify-content: space-between; align-items: center; padding: 10px 14px; background: #F8F9FA; font-size: 13px; }
.chat-session-title { font-weight: 600; color: #303133; }
.chat-session-time { font-size: 12px; color: #909399; }
.chat-messages { padding: 8px 14px; }
.chat-msg { display: flex; gap: 8px; padding: 6px 0; font-size: 13px; border-bottom: 1px solid #F5F5F5; }
.chat-msg:last-child { border-bottom: none; }
.chat-role { flex-shrink: 0; width: 36px; font-size: 12px; color: #909399; }
.chat-msg.assistant .chat-role { color: #7EC8E3; }
.chat-content { color: #303133; word-break: break-all; line-height: 1.5; }
.chat-more { text-align: center; color: #909399; font-size: 12px; padding: 4px 0; }
.empty-state { text-align: center; padding: 40px; color: #909399; font-size: 14px; }
</style>