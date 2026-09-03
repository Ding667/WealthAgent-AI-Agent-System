<template>
  <el-container class="layout-container">
    <!-- 侧边栏 -->
    <el-aside :width="isCollapse ? '72px' : '248px'" class="layout-aside">
      <!-- Logo 区 -->
      <div class="logo" @click="$router.push('/')">
        <div class="logo-mark">W</div>
        <span v-if="!isCollapse" class="logo-text">金融智能Agent</span>
      </div>

      <!-- 导航菜单（撑满中间区域） -->
      <el-menu
        :default-active="activeMenu"
        :collapse="isCollapse"
        router
        class="layout-menu"
      >
        <div class="menu-group" v-if="!isCollapse">核心功能</div>
        <el-menu-item index="/dashboard">
          <el-icon><DataBoard /></el-icon>
          <template #title>财富总览</template>
        </el-menu-item>
        <el-menu-item index="/chat">
          <el-icon><ChatDotRound /></el-icon>
          <template #title>智能对话</template>
        </el-menu-item>

        <div class="menu-group" v-if="!isCollapse">我的</div>
        <el-menu-item index="/reports"><el-icon><TrendCharts /></el-icon><template #title>财务报告</template></el-menu-item>
        <el-menu-item index="/history"><el-icon><Clock /></el-icon><template #title>对话历史</template></el-menu-item>
        <el-menu-item index="/memory"><el-icon><Memo /></el-icon><template #title>AI 记忆</template></el-menu-item>
        <el-menu-item index="/knowledge"><el-icon><Document /></el-icon><template #title>知识库</template></el-menu-item>
        <el-menu-item index="/tools"><el-icon><Cpu /></el-icon><template #title>我的工具</template></el-menu-item>

        <template v-if="isAdmin">
          <div class="menu-group" v-if="!isCollapse">管理</div>
          <el-menu-item index="/admin">
            <el-icon><DataBoard /></el-icon>
            <template #title>运营仪表盘</template>
          </el-menu-item>
          <el-menu-item index="/trace">
            <el-icon><Connection /></el-icon>
            <template #title>Agent Trace</template>
          </el-menu-item>
          <el-menu-item index="/evaluation">
            <el-icon><TrendCharts /></el-icon>
            <template #title>评测</template>
          </el-menu-item>
          <el-menu-item index="/feedback">
            <el-icon><ChatLineSquare /></el-icon>
            <template #title>反馈管理</template>
          </el-menu-item>
          <el-menu-item index="/prompt-workflows"><el-icon><EditPen /></el-icon><template #title>Prompt / Workflow</template></el-menu-item>
          <el-menu-item index="/security-usage"><el-icon><Lock /></el-icon><template #title>安全与用量</template></el-menu-item>
        </template>
      </el-menu>

      <!-- 底部用户区 -->
      <div class="aside-footer">
        <div class="user-card" v-if="userInfo">
          <div class="user-avatar">{{ userInfo.username?.charAt(0).toUpperCase() || 'U' }}</div>
          <div v-if="!isCollapse" class="user-meta">
            <span class="user-name">{{ userInfo.username }}</span>
            <span class="user-role">{{ isAdmin ? '管理员' : '用户' }}</span>
          </div>
        </div>
        <el-button text class="logout-btn" @click="handleLogout" :icon="SwitchButton">
          <span v-if="!isCollapse">退出</span>
        </el-button>
      </div>
    </el-aside>

    <!-- 主体内容 -->
    <el-container class="main-container">
      <el-header class="layout-header">
        <div class="header-left">
          <el-button
            :icon="isCollapse ? Expand : Fold"
            text
            class="collapse-btn"
            @click="isCollapse = !isCollapse"
          />
          <span class="header-title">{{ $route.meta?.title || '金融智能Agent' }}</span>
        </div>
        <div class="header-right">
          <span class="header-time">{{ now }}</span>
        </div>
      </el-header>

      <el-main :class="['layout-main', { 'no-padding': route.path === '/chat' }]">
        <router-view />
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Expand, Fold, SwitchButton, DataBoard, Clock, ChatLineSquare, EditPen, Lock, ChatDotRound, Connection, TrendCharts, Document, Memo, Cpu } from '@element-plus/icons-vue'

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
const isAdmin = computed(() => {
  const u = userInfo.value || {}
  const roles = [].concat(u.role || [], u.roles || []).map(String)
  return roles.some(r => ['admin', 'manager', 'administrator'].includes(r)) || u.is_admin === true
})

function handleLogout() {
  localStorage.removeItem('wealthagent_token')
  localStorage.removeItem('wealthagent_user')
  router.push('/login')
}

const activeMenu = computed(() => route.path)

let timer = null
onMounted(() => {
  timer = setInterval(() => {
    now.value = new Date().toLocaleString('zh-CN', { hour12: false })
  }, 1000)
  now.value = new Date().toLocaleString('zh-CN', { hour12: false })
})
onUnmounted(() => clearInterval(timer))
</script>

<style scoped>
.layout-container {
  height: 100vh;
  overflow: hidden;
  font-family: 'Inter', 'SF Pro Display', 'PingFang SC', 'Microsoft YaHei', sans-serif;
}

/* ========== 侧边栏（撑满全高） ========== */
.layout-aside {
  background: linear-gradient(180deg, #0C0F1A 0%, #111524 100%);
  transition: width 0.3s cubic-bezier(0.4, 0, 0.2, 1);
  overflow: hidden;
  display: flex;
  flex-direction: column;
  border-right: 1px solid rgba(201, 169, 97, 0.12);
  position: relative;
}

/* 顶部装饰线 */
.layout-aside::before {
  content: '';
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: 2px;
  background: linear-gradient(90deg, transparent, #C9A961, transparent);
  opacity: 0.6;
}

/* Logo 区 */
.logo {
  height: 68px;
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 0 20px;
  cursor: pointer;
  border-bottom: 1px solid rgba(255, 255, 255, 0.05);
  flex-shrink: 0;
}

.logo-mark {
  width: 36px;
  height: 36px;
  border-radius: 10px;
  background: linear-gradient(135deg, #C9A961 0%, #E8D5A3 100%);
  color: #0C0F1A;
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 800;
  font-size: 18px;
  flex-shrink: 0;
  box-shadow: 0 4px 12px rgba(201, 169, 97, 0.25);
}

.logo-text {
  font-size: 17px;
  font-weight: 700;
  letter-spacing: 1px;
  background: linear-gradient(135deg, #E8D5A3, #C9A961);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
}

/* 导航菜单（撑满中间） */
.layout-menu {
  flex: 1;
  border-right: none;
  background: transparent !important;
  padding: 12px 12px 12px 12px;
  overflow-y: auto;
  overflow-x: hidden;
}

.layout-menu::-webkit-scrollbar {
  width: 4px;
}
.layout-menu::-webkit-scrollbar-thumb {
  background: rgba(201, 169, 97, 0.2);
  border-radius: 2px;
}

.menu-group {
  font-size: 11px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.3);
  letter-spacing: 1.5px;
  text-transform: uppercase;
  padding: 16px 12px 8px;
}

.layout-menu :deep(.el-menu-item) {
  height: 44px;
  line-height: 44px;
  border-radius: 10px;
  margin-bottom: 4px;
  color: rgba(255, 255, 255, 0.55);
  font-size: 14px;
  font-weight: 500;
  transition: all 0.2s ease;
}

.layout-menu :deep(.el-menu-item:hover) {
  background: rgba(201, 169, 97, 0.08) !important;
  color: #E8D5A3 !important;
}

.layout-menu :deep(.el-menu-item.is-active) {
  background: linear-gradient(135deg, rgba(201, 169, 97, 0.15), rgba(201, 169, 97, 0.05)) !important;
  color: #E8D5A3 !important;
  font-weight: 600;
  box-shadow: inset 0 0 0 1px rgba(201, 169, 97, 0.2);
}

.layout-menu :deep(.el-menu-item .el-icon) {
  font-size: 17px;
}

/* 底部用户区 */
.aside-footer {
  flex-shrink: 0;
  padding: 12px;
  border-top: 1px solid rgba(255, 255, 255, 0.05);
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.user-card {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 10px;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.03);
}

.user-avatar {
  width: 34px;
  height: 34px;
  border-radius: 50%;
  background: linear-gradient(135deg, #C9A961, #E8D5A3);
  color: #0C0F1A;
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 700;
  font-size: 14px;
  flex-shrink: 0;
}

.user-meta {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.user-name {
  font-size: 13px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.85);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.user-role {
  font-size: 11px;
  color: rgba(201, 169, 97, 0.7);
}

.logout-btn {
  justify-content: flex-start;
  color: rgba(255, 255, 255, 0.4) !important;
  font-size: 13px;
  padding: 8px 10px !important;
  border-radius: 8px;
}

.logout-btn:hover {
  color: #EA6668 !important;
  background: rgba(234, 102, 104, 0.08) !important;
}

/* ========== 主区域 ========== */
.main-container {
  background: #F6F7F9;
}

.layout-header {
  background: #FFFFFF;
  border-bottom: 1px solid #ECEEF1;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 24px;
  height: 60px;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.02);
}

.header-left {
  display: flex;
  align-items: center;
  gap: 14px;
}

.collapse-btn {
  color: #8B8FA3 !important;
  padding: 8px !important;
  border-radius: 8px;
}

.collapse-btn:hover {
  background: #F0F1F4 !important;
  color: #1A1D2E !important;
}

.header-title {
  font-size: 16px;
  font-weight: 600;
  color: #1A1D2E;
  letter-spacing: 0.2px;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 16px;
}

.header-time {
  font-family: 'SF Mono', 'Consolas', 'Courier New', monospace;
  font-size: 12px;
  color: #9CA0B0;
  letter-spacing: 0.5px;
}

.layout-main {
  background: #F6F7F9;
  padding: 24px;
  overflow-y: auto;
  height: calc(100vh - 60px);
}

.layout-main.no-padding {
  padding: 0;
  overflow: hidden;
}
</style>
