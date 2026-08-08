<template>
  <div class="chat-app">
    <!-- ========== 登录界面 ========== -->
    <div v-if="!isLoggedIn" class="auth-page">
      <div class="auth-card">
        <div class="auth-header">
          <h2>WealthAgent</h2>
          <p>AI 财富助手</p>
        </div>

        <el-form :model="authForm" :rules="authRules" ref="authFormRef" @submit.prevent>
          <el-form-item prop="username">
            <el-input
              v-model="authForm.username"
              placeholder="用户名"
              :prefix-icon="User"
              size="large"
            />
          </el-form-item>
          <el-form-item prop="password">
            <el-input
              v-model="authForm.password"
              type="password"
              placeholder="密码"
              :prefix-icon="Lock"
              size="large"
              show-password
              @keyup.enter="handleLogin"
            />
          </el-form-item>

          <el-button
            type="primary"
            size="large"
            :loading="authLoading"
            block
            @click="handleLogin"
          >
            登 录
          </el-button>

          <el-button
            text
            size="small"
            style="margin-top:12px;width:100%"
            @click="showRegister = !showRegister"
          >
            {{ showRegister ? '已有账号？去登录' : '没有账号？去注册' }}
          </el-button>

          <template v-if="showRegister">
            <el-form-item prop="confirmPassword" style="margin-top:12px">
              <el-input
                v-model="authForm.confirmPassword"
                type="password"
                placeholder="确认密码"
                :prefix-icon="Lock"
                size="large"
                show-password
              />
            </el-form-item>
            <el-button
              type="success"
              size="large"
              :loading="authLoading"
              block
              @click="handleRegister"
            >
              注 册
            </el-button>
          </template>
        </el-form>

        <p v-if="authError" class="auth-error">{{ authError }}</p>
      </div>
    </div>

    <!-- ========== 聊天界面 ========== -->
    <div v-else class="chat-layout">
      <!-- 会话侧边栏 -->
      <aside :class="['session-sidebar', { collapsed: sidebarCollapsed }]">
        <div class="sidebar-header">
          <el-button type="primary" size="small" @click="handleNewSession" :icon="Plus">
            <span v-if="!sidebarCollapsed">新对话</span>
          </el-button>
          <el-button
            text
            size="small"
            @click="sidebarCollapsed = !sidebarCollapsed"
            style="margin-left:auto"
          >
            <el-icon><component :is="sidebarCollapsed ? Expand : Fold" /></el-icon>
          </el-button>
        </div>

        <div class="session-list" v-if="!sidebarCollapsed">
          <div v-if="sessions.length === 0" class="session-empty">暂无会话</div>
          <div
            v-for="s in sessions"
            :key="s.session_id"
            :class="['session-item', { active: s.session_id === activeSessionId }]"
            @click="switchSession(s.session_id)"
          >
            <span class="session-title">{{ s.title }}</span>
            <el-popconfirm
              title="确定删除此会话？"
              @confirm="handleDeleteSession(s.session_id, $event)"
              @click.stop
            >
              <template #reference>
                <el-button text size="small" type="danger" :icon="Delete" />
              </template>
            </el-popconfirm>
          </div>
        </div>

        <div class="sidebar-footer" v-if="!sidebarCollapsed">
          <el-button text size="small" @click="handleLogout" :icon="SwitchButton">
            退出登录
          </el-button>
        </div>
      </aside>

      <!-- 聊天主区域 -->
      <main class="chat-main">
        <!-- 顶部导航 -->
        <div class="chat-top-bar">
          <el-button text :icon="HomeFilled" @click="goHome">返回首页</el-button>
          <el-button type="primary" size="small" :icon="Plus" @click="handleNewSession">新聊天</el-button>
        </div>

        <!-- 空状态 -->
        <div v-if="messages.length === 0 && !streaming" class="chat-empty">
          <div class="empty-icon">💬</div>
          <h3>欢迎使用 WealthAgent</h3>
          <p>我是您的 AI 财富助手，可以帮您：</p>
          <div class="feature-hints">
            <span>📊 查询基金信息</span>
            <span>📈 评估投资风险</span>
            <span>💰 计算预期收益</span>
            <span>📚 检索金融知识</span>
          </div>
        </div>

        <!-- 消息列表 -->
        <div class="chat-messages" ref="messagesContainer">
          <div
            v-for="(msg, idx) in messages"
            :key="idx"
            :class="['message-row', msg.role]"
          >
            <div class="message-avatar">
              {{ msg.role === 'user' ? '👤' : '🤖' }}
            </div>
            <div :class="['message-bubble', msg.role]">
              <!-- 用户消息：纯文本 -->
              <template v-if="msg.role === 'user'">
                {{ msg.content }}
              </template>
              <!-- AI 消息：Markdown 渲染 -->
              <template v-else>
                <div class="markdown-body" v-html="renderMarkdown(msg.content)" />
                <!-- 工具执行步骤 -->
                <div v-if="msg.toolCalls && msg.toolCalls.length > 0" class="tool-trace">
                  <div class="tool-trace-title">🔧 工具执行 ({{ msg.toolCalls.length }})</div>
                  <div v-for="(tc, ti) in msg.toolCalls" :key="ti" class="tool-step">
                    <div class="tool-step-header">
                      <span class="tool-step-name">{{ tc.tool_name }}</span>
                      <span class="tool-step-time">{{ tc.duration_ms }}ms</span>
                    </div>
                    <div class="tool-step-args">
                      <span v-for="(v, k) in tc.tool_args" :key="k" class="tool-arg">
                        <span class="tool-arg-key">{{ k }}:</span>
                        <span class="tool-arg-val">{{ v }}</span>
                      </span>
                    </div>
                  </div>
                </div>
                <!-- 知识来源 -->
                <div v-if="msg.sources && msg.sources.length > 0" class="rag-sources">
                  <div class="sources-toggle" @click="msg.showSources = !msg.showSources">
                    <span>📚 知识来源 ({{ msg.sources.length }})</span>
                    <span class="toggle-arrow">{{ msg.showSources ? '▼' : '▶' }}</span>
                  </div>
                  <div v-if="msg.showSources" class="sources-list">
                    <div v-for="(src, si) in msg.sources" :key="si" class="source-item">
                      <div class="source-header">
                        <span class="source-doc">📄 {{ src.document_name }}</span>
                        <span v-if="src.category" class="source-cat">📌 {{ src.category }}</span>
                        <span class="source-score">📊 {{ (src.score * 100).toFixed(0) }}%</span>
                      </div>
                      <div class="source-content">{{ src.content }}</div>
                    </div>
                  </div>
                </div>
                <!-- 错误消息 -->
                <div v-if="msg.error" class="msg-error">
                  ⚠️ {{ msg.error }}
                </div>
              </template>
            </div>
          </div>

          <!-- Agent 过程状态 -->
          <div v-if="agentStatus.visible" class="agent-status-bar">
            <div class="status-phase">
              <span class="status-dot" :class="agentStatus.phase" />
              <span class="status-text">{{ agentStatus.message }}</span>
              <span v-if="agentStatus.tools?.length" class="status-tools">
                {{ agentStatus.tools.join(' → ') }}
              </span>
            </div>
          </div>

          <!-- 流式输出中的消息 -->
          <div v-if="streaming" class="message-row assistant">
            <div class="message-avatar">🤖</div>
            <div class="message-bubble assistant">
              <div class="markdown-body" v-html="renderMarkdown(streamContent)" />
              <span class="stream-cursor" />
            </div>
          </div>
        </div>

        <!-- 输入区域 -->
        <div class="chat-input-bar">
          <el-input
            v-model="inputText"
            type="textarea"
            :rows="1"
            :autosize="{ minRows: 1, maxRows: 4 }"
            placeholder="输入您的问题，例如：分析华夏大盘精选基金的风险..."
            :disabled="streaming"
            @keyup.enter.exact="handleSend"
            resize="none"
          />
          <el-button
            type="primary"
            :icon="streaming ? Close : Promotion"
            :loading="false"
            :disabled="!inputText.trim() && !streaming"
            @click="streaming ? abortStream() : handleSend()"
            circle
          />
        </div>

        <!-- 错误提示 -->
        <div v-if="errorMsg" class="chat-error-bar">
          <span>{{ errorMsg }}</span>
          <el-button text size="small" @click="errorMsg = ''">✕</el-button>
        </div>
      </main>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, nextTick, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { User, Lock, Plus, Delete, Expand, Fold, Promotion, Close, SwitchButton, HomeFilled } from '@element-plus/icons-vue'
import { marked } from 'marked'
import {
  isLoggedIn,
  login,
  register,
  getSessions,
  createSession,
  deleteSession,
  getSessionMessages,
  chatStream,
} from '../api/chat.js'

// ---- Markdown 配置 ----
marked.setOptions({
  breaks: true,
  gfm: true,
})

function renderMarkdown(text) {
  if (!text) return ''
  try {
    return marked.parse(text)
  } catch {
    return text.replace(/</g, '&lt;').replace(/>/g, '&gt;')
  }
}

// ---- 路由 ----
const router = useRouter()
function goHome() {
  router.push('/dashboard')
}

// ---- 认证 ----
const authForm = reactive({ username: '', password: '', confirmPassword: '' })
const authFormRef = ref(null)
const authLoading = ref(false)
const authError = ref('')
const showRegister = ref(false)
const loggedIn = ref(isLoggedIn())

const authRules = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
  confirmPassword: [
    {
      validator: (rule, value, callback) => {
        if (value !== authForm.password) callback(new Error('两次密码不一致'))
        else callback()
      },
      trigger: 'blur',
    },
  ],
}

async function handleLogin() {
  authError.value = ''
  if (!authForm.username || !authForm.password) return
  authLoading.value = true
  try {
    await login(authForm.username, authForm.password)
    loggedIn.value = true
    await loadSessions()
  } catch (e) {
    authError.value = e.response?.data?.detail || e.response?.data?.message || e.message || '登录失败，请检查用户名和密码'
  } finally {
    authLoading.value = false
  }
}

async function handleRegister() {
  authError.value = ''
  if (!authForm.username || !authForm.password) return
  if (authForm.password !== authForm.confirmPassword) {
    authError.value = '两次密码不一致'
    return
  }
  authLoading.value = true
  try {
    await register(authForm.username, authForm.password)
    // 注册成功后自动登录
    await login(authForm.username, authForm.password)
    loggedIn.value = true
    await loadSessions()
  } catch (e) {
    authError.value = e.response?.data?.detail || '注册失败'
  } finally {
    authLoading.value = false
  }
}

function handleLogout() {
  clearToken()
  loggedIn.value = false
  activeSessionId.value = null
  messages.value = []
  sessions.value = []
}

// ---- 会话管理 ----
const sessions = ref([])
const activeSessionId = ref(null)
const sidebarCollapsed = ref(false)

async function loadSessions() {
  try {
    const data = await getSessions()
    sessions.value = Array.isArray(data) ? data : (data.data || [])
  } catch {
    // 静默失败
  }
}

async function handleNewSession() {
  try {
    const s = await createSession()
    sessions.value.unshift(s)
    activeSessionId.value = s.session_id
    messages.value = []
  } catch (e) {
    ElMessage.error('创建会话失败')
  }
}

async function switchSession(sessionId) {
  activeSessionId.value = sessionId
  messages.value = []
  errorMsg.value = ''
  try {
    const msgs = await getSessionMessages(sessionId)
    const list = Array.isArray(msgs) ? msgs : (msgs.data || [])
    messages.value = list.map(m => ({
      role: m.role,
      content: m.content,
    }))
  } catch {
    // 静默失败
  }
  await nextTick()
  scrollToBottom()
}

async function handleDeleteSession(sessionId, evt) {
  evt?.stopPropagation?.()
  try {
    await deleteSession(sessionId)
    sessions.value = sessions.value.filter(s => s.session_id !== sessionId)
    if (activeSessionId.value === sessionId) {
      activeSessionId.value = null
      messages.value = []
    }
    ElMessage.success('会话已删除')
  } catch {
    ElMessage.error('删除失败')
  }
}

// ---- 聊天 ----
const messages = ref([])
const inputText = ref('')
const streaming = ref(false)
const streamContent = ref('')
const agentStatus = reactive({ visible: false, phase: '', message: '', tools: [] })
const errorMsg = ref('')
const messagesContainer = ref(null)
let abortFn = null

function scrollToBottom() {
  nextTick(() => {
    const el = messagesContainer.value
    if (el) el.scrollTop = el.scrollHeight
  })
}

function handleSend() {
  const text = inputText.value.trim()
  if (!text || streaming.value) return

  // 如果没有活跃会话，自动创建
  if (!activeSessionId.value) {
    handleNewSession().then(() => {
      if (activeSessionId.value) doSend(text)
    })
    return
  }

  doSend(text)
}

async function doSend(text) {
  // 添加用户消息
  messages.value.push({ role: 'user', content: text })
  inputText.value = ''
  errorMsg.value = ''
  scrollToBottom()

  // 开始流式
  streaming.value = true
  streamContent.value = ''
  agentStatus.visible = false
  agentStatus.phase = ''
  agentStatus.message = ''
  agentStatus.tools = []
  let pendingSources = []
  let pendingToolCalls = []

  abortFn = chatStream(text, activeSessionId.value, {
    onAgentStatus(status) {
      agentStatus.visible = true
      agentStatus.phase = status.phase
      agentStatus.message = status.message
      agentStatus.tools = status.tools || []
      // generating 阶段 → 隐藏状态条
      if (status.phase === 'generating') {
        agentStatus.visible = false
      }
      scrollToBottom()
    },

    onToolCall(toolCall) {
      pendingToolCalls.push(toolCall)
      agentStatus.visible = true
      agentStatus.phase = 'tool'
      agentStatus.message = `调用 ${toolCall.tool_name} 完成`
      scrollToBottom()
    },

    onContent(chunk) {
      streamContent.value += chunk
      scrollToBottom()
    },

    onSources(sources) {
      pendingSources = sources
    },

    onDone() {
      // 将流式内容固化为消息
      if (streamContent.value) {
        messages.value.push({
          role: 'assistant',
          content: streamContent.value,
          sources: pendingSources,
          toolCalls: pendingToolCalls,
          showSources: true,
        })
      }
      streamContent.value = ''
      streaming.value = false
      agentStatus.visible = false
      scrollToBottom()
    },

    onError(msg) {
      errorMsg.value = msg
      if (streamContent.value) {
        messages.value.push({
          role: 'assistant',
          content: streamContent.value,
          error: msg,
          sources: pendingSources,
          toolCalls: pendingToolCalls,
          showSources: true,
        })
      }
      streamContent.value = ''
      streaming.value = false
      agentStatus.visible = false
    },
  })
}

function abortStream() {
  abortFn?.()
  if (streamContent.value) {
    messages.value.push({ role: 'assistant', content: streamContent.value + ' [已中止]' })
  }
  streamContent.value = ''
  streaming.value = false
  agentStatus.visible = false
}

onMounted(async () => {
  if (loggedIn.value) {
    await loadSessions()
  }
})
</script>

<style scoped>
/* ==================== 登录页 ==================== */
.auth-page {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 100vh;
  background: linear-gradient(135deg, #1d1e2c 0%, #2a2b3d 100%);
}

.auth-card {
  width: 400px;
  padding: 40px;
  background: #fff;
  border-radius: 12px;
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.3);
}

.auth-header {
  text-align: center;
  margin-bottom: 32px;
}

.auth-header h2 {
  font-size: 28px;
  color: #409EFF;
  margin: 0;
}

.auth-header p {
  color: #909399;
  margin-top: 8px;
}

.auth-error {
  color: #f56c6c;
  text-align: center;
  margin-top: 16px;
  font-size: 13px;
}

/* ==================== 聊天布局 ==================== */
.chat-layout {
  display: flex;
  height: 100vh;
  overflow: hidden;
}

/* --- 侧边栏 --- */
.session-sidebar {
  width: 260px;
  background: #1d1e2c;
  display: flex;
  flex-direction: column;
  transition: width 0.25s;
  flex-shrink: 0;
}

.session-sidebar.collapsed {
  width: 56px;
}

.sidebar-header {
  display: flex;
  align-items: center;
  padding: 12px;
  gap: 8px;
  border-bottom: 1px solid #2a2b3d;
}

.session-list {
  flex: 1;
  overflow-y: auto;
  padding: 8px;
}

.session-empty {
  color: #6b6f80;
  text-align: center;
  padding: 40px 0;
  font-size: 13px;
}

.session-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 12px;
  border-radius: 8px;
  cursor: pointer;
  color: #a0a8c0;
  margin-bottom: 4px;
  transition: background 0.2s;
}

.session-item:hover {
  background: #2a2b3d;
}

.session-item.active {
  background: #409EFF22;
  color: #409EFF;
}

.session-title {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 13px;
}

.sidebar-footer {
  padding: 12px;
  border-top: 1px solid #2a2b3d;
}

/* --- 聊天主区域 --- */
.chat-main {
  flex: 1;
  display: flex;
  flex-direction: column;
  background: #f5f7fa;
  min-width: 0;
}

.chat-top-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 20px;
  background: #fff;
  border-bottom: 1px solid #e4e7ed;
  flex-shrink: 0;
}

.chat-empty {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  color: #909399;
  gap: 12px;
}

.empty-icon {
  font-size: 56px;
  margin-bottom: 8px;
}

.feature-hints {
  display: flex;
  gap: 16px;
  flex-wrap: wrap;
  justify-content: center;
  margin-top: 8px;
}

.feature-hints span {
  padding: 6px 14px;
  background: #fff;
  border-radius: 20px;
  font-size: 13px;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.06);
}

/* --- 消息区域 --- */
.chat-messages {
  flex: 1;
  overflow-y: auto;
  padding: 20px 24px;
  scroll-behavior: smooth;
}

.message-row {
  display: flex;
  gap: 12px;
  margin-bottom: 20px;
  max-width: 800px;
}

.message-row.user {
  margin-left: auto;
  flex-direction: row-reverse;
}

.message-avatar {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 18px;
  flex-shrink: 0;
  background: #fff;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.08);
}

.message-bubble {
  padding: 12px 16px;
  border-radius: 12px;
  font-size: 14px;
  line-height: 1.7;
  word-break: break-word;
}

.message-bubble.user {
  background: #409EFF;
  color: #fff;
  border-bottom-right-radius: 4px;
}

.message-bubble.assistant {
  background: #fff;
  color: #303133;
  border-bottom-left-radius: 4px;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.06);
}

/* Markdown 内容样式 */
.markdown-body :deep(p) { margin: 0 0 8px 0; }
.markdown-body :deep(p:last-child) { margin-bottom: 0; }
.markdown-body :deep(pre) {
  background: #f0f2f5;
  padding: 12px 16px;
  border-radius: 8px;
  overflow-x: auto;
  font-size: 13px;
  margin: 8px 0;
}
.markdown-body :deep(code) {
  background: #f0f2f5;
  padding: 2px 6px;
  border-radius: 4px;
  font-size: 13px;
}
.markdown-body :deep(table) {
  border-collapse: collapse;
  width: 100%;
  margin: 8px 0;
}
.markdown-body :deep(th), .markdown-body :deep(td) {
  border: 1px solid #dcdfe6;
  padding: 6px 12px;
  text-align: left;
}
.markdown-body :deep(th) { background: #f5f7fa; }
.markdown-body :deep(ul), .markdown-body :deep(ol) { padding-left: 20px; margin: 4px 0; }
.markdown-body :deep(li) { margin: 2px 0; }

.msg-error {
  margin-top: 8px;
  padding: 8px 12px;
  background: #fef0f0;
  border-radius: 6px;
  color: #f56c6c;
  font-size: 13px;
}

/* 工具执行步骤 */
.tool-trace {
  margin-top: 10px;
  border-top: 1px solid #e4e7ed;
  padding-top: 8px;
}

.tool-trace-title {
  font-size: 13px;
  color: #e6a23c;
  font-weight: 600;
  margin-bottom: 6px;
}

.tool-step {
  background: #fdf6ec;
  border: 1px solid #f0d78c;
  border-radius: 6px;
  padding: 8px 12px;
  margin-bottom: 6px;
}

.tool-step-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 4px;
}

.tool-step-name {
  font-size: 13px;
  font-weight: 700;
  color: #e6a23c;
}

.tool-step-time {
  font-size: 11px;
  color: #909399;
}

.tool-step-args {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.tool-arg {
  font-size: 12px;
  background: #fff;
  padding: 2px 8px;
  border-radius: 4px;
  border: 1px solid #e4e7ed;
}

.tool-arg-key {
  color: #909399;
  margin-right: 4px;
}

.tool-arg-val {
  color: #303133;
  font-weight: 500;
}

/* 知识来源 */
.rag-sources {
  margin-top: 12px;
  border-top: 1px solid #e4e7ed;
  padding-top: 10px;
}

.sources-toggle {
  display: flex;
  align-items: center;
  justify-content: space-between;
  cursor: pointer;
  font-size: 13px;
  color: #409EFF;
  font-weight: 600;
  padding: 4px 0;
  user-select: none;
}

.sources-toggle:hover {
  color: #337ecc;
}

.toggle-arrow {
  font-size: 10px;
  margin-left: 8px;
}

.sources-list {
  margin-top: 8px;
}

.source-item {
  background: #f8fafc;
  border: 1px solid #e4e7ed;
  border-radius: 6px;
  padding: 10px 12px;
  margin-bottom: 8px;
}

.source-item:last-child {
  margin-bottom: 0;
}

.source-header {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 6px;
  font-size: 12px;
  flex-wrap: wrap;
}

.source-doc {
  color: #303133;
  font-weight: 600;
}

.source-cat {
  color: #909399;
  background: #f0f2f5;
  padding: 1px 8px;
  border-radius: 10px;
}

.source-score {
  color: #67c23a;
  font-weight: 700;
}

.source-content {
  font-size: 13px;
  color: #606266;
  line-height: 1.6;
  padding: 8px;
  background: #fff;
  border-radius: 4px;
  border-left: 3px solid #409EFF;
  white-space: pre-wrap;
  word-break: break-word;
}

/* Agent 过程状态 */
.agent-status-bar {
  display: flex;
  justify-content: center;
  margin-bottom: 16px;
}

.status-phase {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 16px;
  background: #fff;
  border-radius: 20px;
  box-shadow: 0 2px 8px rgba(64, 158, 255, 0.15);
  font-size: 13px;
  color: #606266;
}

.status-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #409EFF;
  animation: pulse 1.2s ease-in-out infinite;
}

.status-dot.analyzing { background: #e6a23c; }
.status-dot.thinking { background: #9b59b6; }
.status-dot.planning { background: #409EFF; }
.status-dot.rag { background: #67c23a; }
.status-dot.tool { background: #e6a23c; }
.status-dot.reflection { background: #9b59b6; }
.status-dot.generation { background: #409EFF; }

@keyframes pulse {
  0%, 100% { opacity: 1; transform: scale(1); }
  50% { opacity: 0.5; transform: scale(1.3); }
}

.status-tools {
  color: #e6a23c;
  font-family: monospace;
}

/* 流式光标 */
.stream-cursor {
  display: inline-block;
  width: 2px;
  height: 16px;
  background: #409EFF;
  animation: blink 0.8s infinite;
  vertical-align: text-bottom;
  margin-left: 2px;
}

@keyframes blink {
  0%, 100% { opacity: 1; }
  50% { opacity: 0; }
}

/* 输入栏 */
.chat-input-bar {
  display: flex;
  align-items: flex-end;
  gap: 12px;
  padding: 16px 24px;
  background: #fff;
  border-top: 1px solid #e4e7ed;
}

.chat-input-bar :deep(.el-textarea__inner) {
  border-radius: 10px;
  padding: 10px 16px;
  font-size: 14px;
  line-height: 1.6;
}

.chat-error-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 24px;
  background: #fef0f0;
  color: #f56c6c;
  font-size: 13px;
}

/* 响应式 */
@media (max-width: 768px) {
  .session-sidebar { width: 200px; }
  .auth-card { width: 90%; padding: 24px; }
}
</style>
