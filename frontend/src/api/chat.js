/**
 * Chat API：用户端聊天接口 + 会话管理 + 认证。
 *
 * 使用独立的 axios 实例（带 Authorization header），
 * 不与 admin.js 共用 http.js，避免影响管理后台。
 */
import axios from 'axios'

const TOKEN_KEY = 'wealthagent_token'

// ---- Token 管理 ----

export function getToken() {
  return localStorage.getItem(TOKEN_KEY) || ''
}

export function setToken(token) {
  localStorage.setItem(TOKEN_KEY, token)
}

export function clearToken() {
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem('wealthagent_user')
}

export function isLoggedIn() {
  return !!getToken()
}

// ---- 独立 axios 实例（自动带 Token） ----

const chatHttp = axios.create({
  baseURL: '/api',
  timeout: 60000, // SSE 流式响应可能较长
})

chatHttp.interceptors.request.use((config) => {
  const token = getToken()
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// 401 未认证时清除过期 token 并跳转登录页
chatHttp.interceptors.response.use(
  response => response,
  error => {
    if (error.response?.status === 401) {
      clearToken()
      window.location.hash = '#/login'
    }
    return Promise.reject(error)
  },
)

// ---- 认证 ----

/** 登录获取 token */
export async function login(username, password) {
  const res = await chatHttp.post('/auth/login', { username, password })
  const token = res.data?.data?.token || res.data?.token
  if (token) {
    setToken(token)
    // 保存用户信息到 localStorage，供全局使用
    if (res.data?.data?.user) {
      localStorage.setItem('wealthagent_user', JSON.stringify(res.data.data.user))
    }
  }
  return res.data
}

/** 注册 */
export async function register(username, password) {
  return chatHttp.post('/auth/register', { username, password })
}

// ---- 会话管理 ----

/** 获取会话列表 */
export async function getSessions() {
  const res = await chatHttp.get('/conversations', {
    headers: { Authorization: `Bearer ${getToken()}` },
  })
  return res.data
}

/** 创建新会话 */
export async function createSession(title = '新对话') {
  const res = await chatHttp.post('/conversations', null, {
    params: { title },
    headers: { Authorization: `Bearer ${getToken()}` },
  })
  return res.data
}

/** 删除会话 */
export async function deleteSession(sessionId) {
  await chatHttp.delete(`/conversations/${sessionId}`)
}

/** 获取会话消息 */
export async function getSessionMessages(sessionId) {
  const res = await chatHttp.get(`/conversations/${sessionId}/messages`)
  return res.data
}

// ---- 聊天 ----

/**
 * SSE 流式聊天
 *
 * @param {string} message    用户消息
 * @param {number|null} sessionId  会话 ID
 * @param {object} callbacks  事件回调
 *   - onAgentStatus({ phase, message, tool_name, tool_args })   Agent 过程状态
 *   - onToolCall({ tool_name, tool_args, result, duration_ms }) 工具调用执行
 *   - onContent(chunk)                          回答片段
 *   - onSources(sources)                        知识来源列表
 *   - onDone()                                  流结束
 *   - onError(message)                          错误
 *
 * @returns {function} abort 函数，用于取消请求
 */
export function chatStream(message, sessionId, callbacks = {}) {
  const controller = new AbortController()

  const body = { message }
  if (sessionId != null) body.session_id = sessionId

  fetch('/api/chat/stream', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${getToken()}`,
    },
    body: JSON.stringify(body),
    signal: controller.signal,
  }).then(async (response) => {
    if (response.status === 401) {
      clearToken()
      window.location.hash = '#/login'
      callbacks.onError?.('登录已过期，请重新登录')
      return
    }
    if (!response.ok) {
      const text = await response.text()
      callbacks.onError?.(`HTTP ${response.status}: ${text}`)
      return
    }

    const reader = response.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''

    while (true) {
      const { done, value } = await reader.read()
      if (done) break

      buffer += decoder.decode(value, { stream: true })

      // 解析 SSE 帧
      const lines = buffer.split('\n')
      buffer = lines.pop() || '' // 不完整的行保留到下次

      let currentEvent = ''
      for (const line of lines) {
        if (line.startsWith('event: ')) {
          currentEvent = line.slice(7).trim()
        } else if (line.startsWith('data: ')) {
          const data = line.slice(6).trim()
          if (data === '[DONE]') {
            // 不在这里触发 onDone，等 rag_sources 事件
            continue
          }
          try {
            const parsed = JSON.parse(data)
            if (currentEvent === 'agent_status') {
              callbacks.onAgentStatus?.(parsed)
              currentEvent = ''
            } else if (currentEvent === 'tool_call') {
              callbacks.onToolCall?.(parsed)
              currentEvent = ''
            } else if (currentEvent === 'session_title') {
              callbacks.onSessionTitle?.(parsed)
              currentEvent = ''
            } else if (currentEvent === 'rag_sources') {
              callbacks.onSources?.(parsed.sources || [])
              currentEvent = ''
            } else if (currentEvent === 'meta') {
              callbacks.onMeta?.(parsed)
              currentEvent = ''
            } else if (currentEvent === 'error') {
              callbacks.onError?.(parsed.message || '未知错误')
              currentEvent = ''
            } else {
              // 默认：回答内容
              callbacks.onContent?.(parsed.content || '')
            }
          } catch {
            // 非 JSON 数据忽略
          }
        }
      }
    }

    // 流结束后触发 onDone
    callbacks.onDone?.()
  }).catch((err) => {
    if (err.name === 'AbortError') return
    callbacks.onError?.(err.message || '网络错误')
  })

  return () => controller.abort()
}

export function submitChatFeedback(traceId, rating, comment = '') {
  return chatHttp.post(`/chat/${traceId}/feedback`, null, { params: { rating, comment } })
}
