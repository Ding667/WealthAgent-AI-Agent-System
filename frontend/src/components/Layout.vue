<template>
  <el-container class="layout-container">
    <!-- 侧边栏 -->
    <el-aside :width="isCollapse ? '64px' : '220px'" class="layout-aside">
      <div class="logo" @click="$router.push('/')">
        <span v-if="!isCollapse" class="logo-text">WealthAgent</span>
        <span v-else class="logo-text-short">WA</span>
      </div>

      <el-menu
        :default-active="activeMenu"
        :collapse="isCollapse"
        router
        background-color="#1d1e2c"
        text-color="#a0a8c0"
        active-text-color="#409EFF"
      >
        <el-menu-item index="/dashboard">
          <el-icon><DataBoard /></el-icon>
          <template #title>首页</template>
        </el-menu-item>
        <el-menu-item index="/chat">
          <el-icon><ChatDotRound /></el-icon>
          <template #title>智能对话</template>
        </el-menu-item>
        <el-menu-item index="/trace">
          <el-icon><Connection /></el-icon>
          <template #title>Agent Trace</template>
        </el-menu-item>
        <el-menu-item index="/evaluation">
          <el-icon><TrendCharts /></el-icon>
          <template #title>评测</template>
        </el-menu-item>
        <el-menu-item index="/knowledge">
          <el-icon><Document /></el-icon>
          <template #title>知识库</template>
        </el-menu-item>
        <el-menu-item index="/feedback">
          <el-icon><ChatLineSquare /></el-icon>
          <template #title>反馈</template>
        </el-menu-item>
      </el-menu>
    </el-aside>

    <!-- 主体内容 -->
    <el-container>
      <el-header class="layout-header">
        <div class="header-left">
          <el-button
            :icon="isCollapse ? Expand : Fold"
            text
            @click="isCollapse = !isCollapse"
          />
          <span class="header-title">{{ $route.meta?.title || '管理后台' }}</span>
        </div>
        <div class="header-right">
          <span class="header-user" v-if="userInfo">{{ userInfo.username }}</span>
          <el-button text size="small" type="danger" @click="handleLogout" :icon="SwitchButton">
            退出
          </el-button>
          <span class="header-time">{{ now }}</span>
        </div>
      </el-header>

      <el-main class="layout-main">
        <router-view />
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Expand, Fold, SwitchButton } from '@element-plus/icons-vue'

const route = useRoute()
const router = useRouter()
const isCollapse = ref(false)
const now = ref('')

const userInfo = ref(null)
try {
  const raw = localStorage.getItem('wealthagent_user')
  if (raw) userInfo.value = JSON.parse(raw)
} catch {
  // ignore
}

function handleLogout() {
  localStorage.removeItem('wealthagent_token')
  localStorage.removeItem('wealthagent_user')
  router.push('/login')
}

const activeMenu = computed(() => route.path)

let timer = null
onMounted(() => {
  timer = setInterval(() => {
    now.value = new Date().toLocaleString('zh-CN')
  }, 1000)
  now.value = new Date().toLocaleString('zh-CN')
})
onUnmounted(() => clearInterval(timer))
</script>

<style scoped>
.layout-container {
  height: 100vh;
  overflow: hidden;
}

.layout-aside {
  background-color: #1d1e2c;
  transition: width 0.3s;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

.logo {
  height: 60px;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  color: #409EFF;
  font-weight: 700;
  border-bottom: 1px solid #2a2b3d;
}

.logo-text {
  font-size: 18px;
  letter-spacing: 2px;
}

.logo-text-short {
  font-size: 16px;
}

.layout-header {
  background: #fff;
  border-bottom: 1px solid #e4e7ed;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 20px;
  height: 60px;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 12px;
}

.header-title {
  font-size: 16px;
  font-weight: 600;
  color: #303133;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 12px;
  color: #909399;
  font-size: 13px;
}

.header-user {
  color: #409EFF;
  font-weight: 600;
  font-size: 14px;
}

.header-time {
  font-family: 'Courier New', monospace;
}

.layout-main {
  background: #f5f7fa;
  padding: 20px;
  overflow-y: auto;
  height: calc(100vh - 60px);
}

.el-menu {
  border-right: none;
}

.el-menu-item.is-active {
  background-color: #2a2b3d !important;
}
</style>
