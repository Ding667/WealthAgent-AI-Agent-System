<template>
  <div class="auth-page">
    <div class="auth-card">
      <div class="auth-header">
        <h2>金融智能Agent</h2>
        <p>AI 财富助手 · 注册</p>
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
            placeholder="密码（至少6位）"
            :prefix-icon="Lock"
            size="large"
            show-password
          />
        </el-form-item>
        <el-form-item>
          <el-input
            v-model="form.confirmPassword"
            type="password"
            placeholder="确认密码"
            :prefix-icon="Lock"
            size="large"
            show-password
            @keyup.enter="handleRegister"
          />
        </el-form-item>

        <el-button
          type="primary"
          size="large"
          :loading="loading"
          block
          @click="handleRegister"
        >
          注 册
        </el-button>

        <p class="auth-link">
          已有账号？
          <el-link type="primary" @click="$router.push('/login')">去登录</el-link>
        </p>

        <p class="security-note">请勿填写银行卡密码等敏感信息。注册后可随时删除会话和反馈记录。</p>
      </el-form>
    </div>
  </div>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { User, Lock } from '@element-plus/icons-vue'
import { register } from '../api/chat.js'

const router = useRouter()
const loading = ref(false)

const form = reactive({
  username: '',
  password: '',
  confirmPassword: '',
})

// 后端错误码 → 中文提示（code 优先，兜底用后端中文 message）
function registerErrorMsg(code, fallback) {
  const map = {
    40001: '请输入账号和密码',
    40901: '该账号已被注册，请直接登录',
  }
  return map[code] || fallback || '注册失败，请稍后重试'
}

async function handleRegister() {
  if (loading.value) return
  const username = (form.username || '').trim()
  const password = form.password || ''
  const confirmPassword = form.confirmPassword || ''

  if (!username) {
    ElMessage.error('请输入账号')
    return
  }
  if (!password) {
    ElMessage.error('请输入密码')
    return
  }
  if (!confirmPassword) {
    ElMessage.error('请输入密码')
    return
  }
  if (password !== confirmPassword) {
    ElMessage.error('两次输入的密码不一致')
    return
  }

  loading.value = true
  try {
    await register(username, password)
    ElMessage.success('注册成功，请登录')
    router.push('/login')
  } catch (e) {
    const msg = e.response?.data?.message
    ElMessage.error(registerErrorMsg(e.response?.data?.code, typeof msg === 'string' ? msg : null))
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
  background: linear-gradient(135deg, #0F0F1A 0%, #1A1A2E 100%);
}

.auth-card {
  width: 420px;
  padding: 44px 40px;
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
  color: #C9A227;
  margin: 0;
  letter-spacing: 2px;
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

.auth-success {
  color: #788C5D;
  text-align: center;
  margin-top: 16px;
  font-size: 13px;
}

.security-note { color:#8B8378; font-size:12px; line-height:1.6; text-align:center; margin:18px 0 0; }
</style>
