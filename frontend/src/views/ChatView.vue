<template>
  <div class="chat-app">
    <div class="chat-layout">
      <!-- 聊天主区域 -->
      <main class="chat-main">
        <!-- 顶部导航 -->
        <div class="chat-top-bar">
          <el-button type="primary" size="small" :icon="Plus" @click="handleNewSession">新聊天</el-button>
        </div>

        <!-- 空状态 -->
        <div v-if="messages.length === 0 && !streaming" class="chat-empty">
          <div class="empty-icon">◌</div>
          <h3>你的 AI 财富顾问</h3>
          <p>从一个真实目标开始，我会先了解你的情况，再给出有依据的解释和测算。</p>
          <div class="feature-hints">
            <button v-for="item in scenarioPrompts" :key="item.title" class="scenario-chip" @click="inputText = item.prompt; handleSend()"><b>{{ item.title }}</b><span>{{ item.desc }}</span></button>
          </div>
          <div class="chat-disclaimer">教育信息与演示数据不构成投资建议。涉及具体交易前，请核验官方披露信息。</div>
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
                    <div v-if="tc.result" class="tool-result"><span>结构化结果</span><code>{{ formatToolResult(tc.result) }}</code></div>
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
                <div v-if="msg.content && !msg.error" class="message-actions">
                  <span v-if="msg.feedbackSubmitted" class="feedback-done">已记录反馈</span>
                  <template v-else>
                    <el-button text size="small" @click="submitFeedback(msg, 5)">有帮助</el-button>
                    <el-button text size="small" @click="submitFeedback(msg, 2)">指出问题</el-button>
                  </template>
                </div>
                <div v-if="msg.content && !msg.error" class="finance-safety"><span>风险提示</span> 内容用于金融知识学习和情景测算，不构成投资建议；请核验数据日期与官方披露。</div>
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
import { useRouter, useRoute } from 'vue-router'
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
  submitChatFeedback,
} from '../api/chat.js'

// ---- Markdown 配置 ----
marked.setOptions({
  breaks: true,
  gfm: true,
})

/**
 * 清理 DeepSeek DSML 标签（工具调用的内部 XML 格式）
 * 例如: <| | DSML | | tool_calls>, <|/ | DSML | | tool_calls>
 */
function cleanDSMLTags(text) {
  if (!text) return ''
  // 匹配所有 DSML 标签：<| ...> 或 </| ...>（< 和 | 之间可能有空格）
  return text.replace(/<\/?\s*\|\s*\|\s*DSML\s*\|\s*\|[^>]*>/gi, '').trim()
}

function renderMarkdown(text) {
  if (!text) return ''
  const cleaned = cleanDSMLTags(text)
  try {
    return marked.parse(cleaned)
  } catch {
    return cleaned.replace(/</g, '&lt;').replace(/>/g, '&gt;')
  }
}

// ---- 路由 ----
const router = useRouter()
const route = useRoute()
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
    if (e.response?.status === 401) {
      ElMessage.error('登录已过期，请重新登录')
    } else if (e.message?.includes('Network') || !e.response) {
      ElMessage.error('无法连接服务器，请检查后端服务是否在运行')
    } else {
      ElMessage.error('创建会话失败：' + (e.response?.data?.detail || e.message || '未知错误'))
    }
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
const scenarioPrompts = [
  { title: '建立应急金', desc: '根据收入和支出建立安全垫', prompt: '我想建立应急金，请先问我需要了解哪些收入、支出和家庭情况。' },
  { title: '规划购房目标', desc: '拆解期限、月投入与情景', prompt: '我计划 3 年后买房，请帮我建立目标并比较不同储蓄方案。' },
  { title: '理解基金风险', desc: '解释波动、回撤与风险等级', prompt: '请用通俗语言解释指数基金的风险，并说明我还需要提供哪些信息。' },
  { title: '测算长期收益', desc: '比较本金、收益与通胀影响', prompt: '请帮我测算每月投入 3000 元、持续 10 年的三种收益情景。' },
]
const messagesContainer = ref(null)
const pendingTraceId = ref(null)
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
  let pendingTraceId = null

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

    onMeta(meta) {
      pendingTraceId = meta.trace_id || meta.traceId || null
    },

    onSessionTitle(data) {
      // 更新会话列表中的标题
      const s = sessions.value.find(x => x.session_id === data.session_id)
      if (s) s.title = data.title
    },

    onDone() {
      // 如果用到了知识库或工具，在回答末尾追加来源说明
      if (streamContent.value) {
        let finalContent = streamContent.value
        const refs = []
        if (pendingSources.length > 0) {
          const names = pendingSources.map(s => s.document_name).filter(Boolean).join('、')
          if (names) refs.push(`知识库：${names}`)
        }
        if (pendingToolCalls.length > 0) {
          const tools = pendingToolCalls.map(t => t.tool_name).join('、')
          if (tools) refs.push(`工具调用：${tools}`)
        }
        if (refs.length > 0) {
          finalContent += `\n\n---\n📎 **参考来源**：${refs.join('；')}`
        }
        messages.value.push({
          role: 'assistant',
          content: finalContent,
          sources: pendingSources,
          toolCalls: pendingToolCalls,
          trace_id: pendingTraceId,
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
          trace_id: pendingTraceId,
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
function formatToolResult(result) {
  try { const text = typeof result === 'string' ? result : JSON.stringify(result); return text.length > 420 ? `${text.slice(0, 420)}…` : text } catch { return '结果不可预览' }
}

async function submitFeedback(msg, rating) {
  if (!msg.trace_id) { ElMessage.info('这条回答没有可用的 Trace，请稍后重试'); return }
  try { await submitChatFeedback(msg.trace_id, rating); msg.feedbackSubmitted = true; ElMessage.success('感谢反馈') }
  catch { ElMessage.error('反馈提交失败，请稍后重试') }
}

onMounted(async () => {
  if (route.query.prompt) inputText.value = String(route.query.prompt)
  if (loggedIn.value) {
    await loadSessions()
    if (route.query.session) await switchSession(Number(route.query.session))
  }
})
</script>

<style scoped>
/* ==================== 聊天布局 ==================== */
.chat-app {
  height: 100%;
  display: flex;
}

.chat-layout {
  display: flex;
  flex: 1;
  height: 100%;
  overflow: hidden;
}

/* --- 侧边栏 --- */
.session-sidebar {
  width: 260px;
  background: linear-gradient(180deg, #0C0F1A 0%, #111524 100%);
  display: flex;
  flex-direction: column;
  transition: width 0.25s;
  flex-shrink: 0;
  border-right: 1px solid rgba(201, 169, 97, 0.1);
}

.session-sidebar.collapsed {
  width: 56px;
}

.sidebar-header {
  display: flex;
  align-items: center;
  padding: 12px;
  gap: 8px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
}

.session-list {
  flex: 1;
  overflow-y: auto;
  padding: 8px;
}

.session-empty {
  color: rgba(255, 255, 255, 0.45);
  text-align: center;
  padding: 40px 0;
  font-size: 13px;
}

.session-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 12px;
  border-radius: 10px;
  cursor: pointer;
  color: rgba(255, 255, 255, 0.6);
  margin-bottom: 4px;
  transition: all 0.2s ease;
}

.session-item:hover {
  background: rgba(255, 255, 255, 0.06);
  color: rgba(255, 255, 255, 0.85);
}

.session-item.active {
  background: rgba(201, 169, 97, 0.15);
  color: #C9A961;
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
  border-top: 1px solid rgba(255, 255, 255, 0.06);
}

/* --- 聊天主区域 --- */
.chat-main {
  flex: 1;
  display: flex;
  flex-direction: column;
  background: #F6F7F9;
  min-width: 0;
}

.chat-top-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 24px;
  background: #fff;
  border-bottom: 1px solid #ECEEF1;
  flex-shrink: 0;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.02);
}

.chat-empty {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  color: #8B8FA3;
  gap: 12px;
}

.empty-icon {
  font-size: 40px;
  margin-bottom: 8px;
  width: 72px;
  height: 72px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 20px;
  background: linear-gradient(135deg, rgba(201, 169, 97, 0.1), rgba(201, 169, 97, 0.03));
  border: 1px solid rgba(201, 169, 97, 0.15);
}

.feature-hints {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
  justify-content: center;
  margin-top: 8px;
  max-width: 760px;
}

.scenario-chip {
  display:flex; flex-direction:column; align-items:flex-start; gap:4px; text-align:left;
  padding: 11px 14px; min-width: 220px; border:1px solid #ECEEF1; border-radius:8px;
  background:#fff; color:#1A1D2E; cursor:pointer; transition:all .18s;
}
.scenario-chip:hover { border-color:#C9A961; box-shadow:0 4px 16px rgba(201,169,97,.15); transform: translateY(-1px); }
.scenario-chip span { color:#8B8FA3; font-size:12px; }
.chat-disclaimer { max-width:680px; color:#8B8FA3; font-size:12px; text-align:center; line-height:1.6; margin-top:8px; }
.message-actions { border-top:1px solid #ECEEF1; margin-top:12px; padding-top:6px; }
.finance-safety { margin-top:8px; padding:8px 10px; border-left:3px solid #D97757; background:#FDF8EC; color:#A88B4A; font-size:12px; line-height:1.5; }
.finance-safety span { font-weight:600; margin-right:6px; }
.tool-result { margin-top:8px; padding:8px; border-radius:4px; background:#F6F7F9; color:#8B8FA3; font-size:12px; }
.tool-result span { display:block; font-weight:600; margin-bottom:4px; color:#A88B4A; }
.tool-result code { white-space:pre-wrap; word-break:break-word; font-family:ui-monospace, SFMono-Regular, Consolas, monospace; }
@media (max-width:700px) { .scenario-chip { min-width: 0; width:100%; } .feature-hints { padding:0 18px; } .chat-empty { padding:24px 10px; } }

/* --- 消息区域 --- */
.chat-messages {
  flex: 1;
  overflow-y: auto;
  padding: 24px;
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
  background: linear-gradient(135deg, #C9A961 0%, #B8943F 100%);
  color: #fff;
  border-bottom-right-radius: 4px;
  box-shadow: 0 2px 8px rgba(201, 169, 97, 0.25);
}

.message-bubble.assistant {
  background: #fff;
  color: #1A1D2E;
  border-bottom-left-radius: 4px;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.06);
}

/* Markdown 内容样式 */
.markdown-body :deep(p) { margin: 0 0 8px 0; }
.markdown-body :deep(p:last-child) { margin-bottom: 0; }
.markdown-body :deep(pre) {
  background: #F0F1F4;
  padding: 12px 16px;
  border-radius: 8px;
  overflow-x: auto;
  font-size: 13px;
  margin: 8px 0;
}
.markdown-body :deep(code) {
  background: #F0F1F4;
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
  border: 1px solid #ECEEF1;
  padding: 6px 12px;
  text-align: left;
}
.markdown-body :deep(th) { background: #F6F7F9; }
.markdown-body :deep(ul), .markdown-body :deep(ol) { padding-left: 20px; margin: 4px 0; }
.markdown-body :deep(li) { margin: 2px 0; }

.msg-error {
  margin-top: 8px;
  padding: 8px 12px;
  background: #FDF0EE;
  border-radius: 6px;
  color: #C0392B;
  font-size: 13px;
}

/* 工具执行步骤 */
.tool-trace {
  margin-top: 10px;
  border-top: 1px solid #ECEEF1;
  padding-top: 8px;
}

.tool-trace-title {
  font-size: 13px;
  color: #D97757;
  font-weight: 600;
  margin-bottom: 6px;
}

.tool-step {
  background: #FDF8EC;
  border: 1px solid rgba(201, 169, 97, 0.3);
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
  color: #D97757;
}

.tool-step-time {
  font-size: 11px;
  color: #8B8FA3;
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
  border: 1px solid #ECEEF1;
}

.tool-arg-key {
  color: #8B8FA3;
  margin-right: 4px;
}

.tool-arg-val {
  color: #1A1D2E;
  font-weight: 500;
}

/* 知识来源 */
.rag-sources {
  margin-top: 12px;
  border-top: 1px solid #ECEEF1;
  padding-top: 10px;
}

.sources-toggle {
  display: flex;
  align-items: center;
  justify-content: space-between;
  cursor: pointer;
  font-size: 13px;
  color: #C9A961;
  font-weight: 600;
  padding: 4px 0;
  user-select: none;
}

.sources-toggle:hover {
  color: #A88B4A;
}

.toggle-arrow {
  font-size: 10px;
  margin-left: 8px;
}

.sources-list {
  margin-top: 8px;
}

.source-item {
  background: #F6F7F9;
  border: 1px solid #ECEEF1;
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
  color: #1A1D2E;
  font-weight: 600;
}

.source-cat {
  color: #8B8FA3;
  background: #F0F1F4;
  padding: 1px 8px;
  border-radius: 10px;
}

.source-score {
  color: #788C5D;
  font-weight: 700;
}

.source-content {
  font-size: 13px;
  color: #1A1D2E;
  line-height: 1.6;
  padding: 8px;
  background: #fff;
  border-radius: 4px;
  border-left: 3px solid #C9A961;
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
  padding: 8px 18px;
  background: #fff;
  border-radius: 20px;
  box-shadow: 0 2px 12px rgba(201, 169, 97, 0.12);
  font-size: 13px;
  color: #1A1D2E;
  border: 1px solid rgba(201, 169, 97, 0.15);
}

.status-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #C9A961;
  animation: pulse 1.2s ease-in-out infinite;
}

.status-dot.analyzing { background: #D97757; }
.status-dot.thinking { background: #9b59b6; }
.status-dot.planning { background: #C9A961; }
.status-dot.rag { background: #788C5D; }
.status-dot.tool { background: #D97757; }
.status-dot.reflection { background: #9b59b6; }
.status-dot.generation { background: #C9A961; }

@keyframes pulse {
  0%, 100% { opacity: 1; transform: scale(1); }
  50% { opacity: 0.5; transform: scale(1.3); }
}

.status-tools {
  color: #D97757;
  font-family: monospace;
}

/* 流式光标 */
.stream-cursor {
  display: inline-block;
  width: 2px;
  height: 16px;
  background: #C9A961;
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
  border-top: 1px solid #ECEEF1;
  box-shadow: 0 -2px 8px rgba(0, 0, 0, 0.02);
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
  background: #FDF0EE;
  color: #C0392B;
  font-size: 13px;
}

/* 响应式 */
@media (max-width: 768px) {
  .session-sidebar { width: 200px; }
  .auth-card { width: 90%; padding: 24px; }
}
</style>
