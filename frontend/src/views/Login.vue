<template>
  <div class="auth-page">
    <div class="auth-card">
      <div class="auth-header">
        <h2>WealthAgent</h2>
        <p>AI 财富助手 · 登录</p>
      </div>

      <el-form ref="formRef" :model="form" :rules="rules" @submit.prevent>
        <el-form-item prop="username">
          <el-input
            v-model="form.username"
            placeholder="用户名"
            :prefix-icon="User"
            size="large"
          />
        </el-form-item>
        <el-form-item prop="password">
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

        <p v-if="error" class="auth-error">{{ error }}</p>
      </el-form>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive } from 'vue'
import { useRouter } from 'vue-router'
import { User, Lock } from '@element-plus/icons-vue'
import { login } from '../api/chat.js'

const router = useRouter()
const formRef = ref(null)
const loading = ref(false)
const error = ref('')

const form = reactive({
  username: '',
  password: '',
})

const rules = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
}

async function handleLogin() {
  error.value = ''
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return

  loading.value = true
  try {
    await login(form.username, form.password)
    router.push('/dashboard')
  } catch (e) {
    const detail = e.response?.data?.detail
    const msg = e.response?.data?.message
    error.value = typeof detail === 'string'
      ? detail
      : (typeof msg === 'string' ? msg : '登录失败，请检查用户名和密码')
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
  background: linear-gradient(135deg, #1d1e2c 0%, #2a2b3d 100%);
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
  color: #409EFF;
  margin: 0;
  letter-spacing: 2px;
}

.auth-header p {
  color: #909399;
  margin-top: 8px;
  font-size: 14px;
}

.auth-link {
  text-align: center;
  margin-top: 16px;
  color: #909399;
  font-size: 13px;
}

.auth-error {
  color: #f56c6c;
  text-align: center;
  margin-top: 16px;
  font-size: 13px;
}
</style>
