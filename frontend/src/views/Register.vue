<template>
  <div class="auth-page">
    <div class="auth-card">
      <div class="auth-header">
        <h2>WealthAgent</h2>
        <p>AI 财富助手 · 注册</p>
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
            placeholder="密码（至少6位）"
            :prefix-icon="Lock"
            size="large"
            show-password
          />
        </el-form-item>
        <el-form-item prop="confirmPassword">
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

        <p v-if="error" class="auth-error">{{ error }}</p>
        <p v-if="success" class="auth-success">{{ success }}</p>
      </el-form>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive } from 'vue'
import { useRouter } from 'vue-router'
import { User, Lock } from '@element-plus/icons-vue'
import { register } from '../api/chat.js'

const router = useRouter()
const formRef = ref(null)
const loading = ref(false)
const error = ref('')
const success = ref('')

const form = reactive({
  username: '',
  password: '',
  confirmPassword: '',
})

const validateConfirm = (rule, value, callback) => {
  if (value !== form.password) {
    callback(new Error('两次密码不一致'))
  } else {
    callback()
  }
}

const rules = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  password: [
    { required: true, message: '请输入密码', trigger: 'blur' },
    { min: 6, message: '密码至少6位', trigger: 'blur' },
  ],
  confirmPassword: [
    { required: true, message: '请确认密码', trigger: 'blur' },
    { validator: validateConfirm, trigger: 'blur' },
  ],
}

async function handleRegister() {
  error.value = ''
  success.value = ''
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return

  loading.value = true
  try {
    await register(form.username, form.password)
    success.value = '注册成功，即将跳转到登录页...'
    setTimeout(() => {
      router.push('/login')
    }, 1500)
  } catch (e) {
    const detail = e.response?.data?.detail
    const msg = e.response?.data?.message
    error.value = typeof detail === 'string'
      ? detail
      : (typeof msg === 'string' ? msg : '注册失败，请重试')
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

.auth-success {
  color: #67c23a;
  text-align: center;
  margin-top: 16px;
  font-size: 13px;
}
</style>
