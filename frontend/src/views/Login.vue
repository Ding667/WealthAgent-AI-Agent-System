<template>
  <div class="auth-page">
    <div class="auth-card">
      <div class="auth-header">
        <h2>金融智能Agent</h2>
        <p>AI 财富助手 · 登录</p>
      </div>

      <el-form :model="form" @submit.prevent>
        <el-form-item>
          <el-input
            v-model="form.username"
            placeholder="账号"
            :prefix-icon="User"
            size="large"
          />
        </el-form-item>
        <el-form-item>
          <el-input
            v-model="form.password"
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
          :loading="loading"
          block
          @click="handleLogin"
        >
          登 录
        </el-button>

        <p class="auth-link">
          还没有账号？
          <el-link type="primary" @click="$router.push('/register')">立即注册</el-link>
        </p>

        <p class="security-note">登录即表示你同意隐私政策。我们仅使用你主动提供的信息生成个性化解释，不会自动执行交易。</p>
      </el-form>
    </div>
  </div>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { User, Lock } from '@element-plus/icons-vue'
import { login } from '../api/chat.js'

const router = useRouter()
const loading = ref(false)

const form = reactive({
  username: '',
  password: '',
})

// 后端错误码 → 中文提示（code 优先，兜底用后端中文 message）
function loginErrorMsg(code, fallback) {
  const map = {
    40001: '请输入账号和密码',
    40401: '账号不存在，请先注册',
    40102: '密码错误，请重新输入',
  }
  return map[code] || fallback || '登录失败，请稍后重试'
}

async function handleLogin() {
  if (loading.value) return
  const username = (form.username || '').trim()
  const password = form.password || ''

  if (!username || !password) {
    ElMessage.error('请输入账号和密码')
    return
  }

  loading.value = true
  try {
    await login(username, password)
    ElMessage.success('登录成功，正在进入 金融智能Agent')
    let user = {}
    try { user = JSON.parse(localStorage.getItem('wealthagent_user') || '{}') } catch {}
    const roles = [].concat(user.role || [], user.roles || []).map(String)
    const target = roles.some(r => ['admin', 'manager', 'administrator'].includes(r)) || user.is_admin === true
      ? '/admin/dashboard'
      : '/dashboard'
    router.push(target)
  } catch (e) {
    const msg = e.response?.data?.message
    ElMessage.error(loginErrorMsg(e.response?.data?.code, typeof msg === 'string' ? msg : null))
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.auth-page {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 100vh;
  background: #0F0F1A;
  position: relative;
  overflow: hidden;
}

.auth-page::before {
  content: '';
  position: absolute;
  top: -50%;
  left: -50%;
  width: 200%;
  height: 200%;
  background: radial-gradient(circle at 50% 50%, rgba(201, 162, 39, 0.08) 0%, transparent 60%);
  pointer-events: none;
}

.auth-card {
  width: 420px;
  padding: 44px 40px;
  background: #fff;
  border-radius: 14px;
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.3), 0 0 0 1px rgba(201, 162, 39, 0.15);
  position: relative;
  z-index: 1;
}

.auth-header {
  text-align: center;
  margin-bottom: 32px;
}

.auth-header h2 {
  font-size: 28px;
  margin: 0;
  letter-spacing: 2px;
  font-family: 'Poppins', 'Microsoft YaHei', sans-serif;
  background: linear-gradient(135deg, #C9A227, #D4AF37, #F0D878);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
}

.auth-header p {
  color: #8B8378;
  margin-top: 8px;
  font-size: 14px;
}

.auth-link {
  text-align: center;
  margin-top: 16px;
  color: #8B8378;
  font-size: 13px;
}

.auth-error {
  color: #C0392B;
  text-align: center;
  margin-top: 16px;
  font-size: 13px;
}

.security-note { color: #B0AEA5; font-size: 12px; line-height: 1.6; text-align: center; margin: 18px 0 0; }
</style>
