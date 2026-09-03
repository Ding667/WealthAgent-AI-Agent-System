import { createRouter, createWebHashHistory } from 'vue-router'
import Layout from '../components/Layout.vue'
import AdminLayout from '../components/AdminLayout.vue'

const routes = [
  // ---- 认证页（无需登录）----
  {
    path: '/login',
    name: 'Login',
    component: () => import('../views/Login.vue'),
    meta: { title: '登录', guest: true },
  },
  {
    path: '/register',
    name: 'Register',
    component: () => import('../views/Register.vue'),
    meta: { title: '注册', guest: true },
  },
  // ---- 用户端（需登录）----
  {
    path: '/',
    component: Layout,
    redirect: '/dashboard',
    children: [
      {
        path: 'dashboard',
        name: 'Dashboard',
        component: () => import('../views/WealthDashboard.vue'),
        meta: { title: '财富总览', icon: 'DataBoard', user: true },
      },
      {
        path: 'chat',
        name: 'Chat',
        component: () => import('../views/ChatView.vue'),
        meta: { title: '智能对话', icon: 'ChatDotRound', user: true },
      },
      {
        path: 'knowledge',
        name: 'Knowledge',
        component: () => import('../views/Knowledge.vue'),
        meta: { title: '知识库', icon: 'Document', user: true },
      },
      {
        path: 'reports', name: 'FinancialReports',
        component: () => import('../views/FinancialReports.vue'),
        meta: { title: '财务报告', icon: 'TrendCharts', user: true },
      },
      {
        path: 'memory', name: 'MemoryManage',
        component: () => import('../views/MemoryManage.vue'),
        meta: { title: 'AI 记忆', icon: 'Memo', user: true },
      },
      {
        path: 'tools', name: 'MyTools',
        component: () => import('../views/MyTools.vue'),
        meta: { title: '我的工具', icon: 'Cpu', user: true },
      },
      {
        path: 'history', name: 'History', component: () => import('../views/UserFeature.vue'),
        meta: { title: '对话历史', user: true, feature: 'history' },
      },
    ],
  },
  // ---- 管理后台（需管理员登录）----
  {
    path: '/admin',
    component: AdminLayout,
    redirect: '/admin/dashboard',
    children: [
      {
        path: 'dashboard',
        name: 'AdminDashboard',
        component: () => import('../views/admin/AdminDashboard.vue'),
        meta: { title: '运营仪表盘', admin: true },
      },
      {
        path: 'users',
        name: 'AdminUsers',
        component: () => import('../views/admin/AdminUsers.vue'),
        meta: { title: '用户管理', admin: true },
      },
      {
        path: 'api-keys',
        name: 'AdminApiKeys',
        component: () => import('../views/admin/AdminApiKeys.vue'),
        meta: { title: 'API Key 管理', admin: true },
      },
      {
        path: 'rag',
        name: 'AdminRag',
        component: () => import('../views/admin/AdminRag.vue'),
        meta: { title: 'RAG 全局管理', admin: true },
      },
      {
        path: 'tools',
        name: 'AdminTools',
        component: () => import('../views/admin/AdminTools.vue'),
        meta: { title: 'Tool 全局管理', admin: true },
      },
      {
        path: 'logs',
        name: 'AdminLogs',
        component: () => import('../views/admin/AdminLogs.vue'),
        meta: { title: '系统日志', admin: true },
      },
    ],
  },
  // ---- 404 通配路由 ----
  {
    path: '/:pathMatch(.*)*',
    name: 'NotFound',
    redirect: '/dashboard',
  },
]

const router = createRouter({
  history: createWebHashHistory(),
  routes,
})

// 导航守卫：未登录时跳转登录页
router.beforeEach((to, from, next) => {
  const token = localStorage.getItem('wealthagent_token')
  let user = {}
  try { user = JSON.parse(localStorage.getItem('wealthagent_user') || '{}') } catch {}
  const roles = [].concat(user.role || [], user.roles || []).map(String)
  const isAdmin = roles.some(r => ['admin', 'manager', 'administrator'].includes(r)) || user.is_admin === true

  // 已登录用户访问登录/注册页 → 跳转对应首页
  if (token && to.meta.guest) {
    next(isAdmin ? '/admin/dashboard' : '/dashboard')
    return
  }

  // 未登录用户访问需要认证的页面 → 跳转登录
  if (!token && !to.meta.guest) {
    next('/login')
    return
  }

  // 管理员页面 → 只有管理员能访问
  if (to.meta.admin && !isAdmin) {
    next('/dashboard')
    return
  }

  // 普通用户页面 → 管理员不能访问，重定向到后台
  if (to.meta.user && isAdmin && !to.path.startsWith('/admin')) {
    next('/admin/dashboard')
    return
  }

  next()
})

export default router