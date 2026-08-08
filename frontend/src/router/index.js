import { createRouter, createWebHashHistory } from 'vue-router'
import Layout from '../components/Layout.vue'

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
  // ---- AI 助手（独立页面，ChatView 自带登录判断）----
  {
    path: '/chat',
    name: 'Chat',
    component: () => import('../views/ChatView.vue'),
    meta: { title: 'AI 助手' },
  },
  // ---- 管理后台（需登录）----
  {
    path: '/',
    component: Layout,
    redirect: '/dashboard',
    children: [
      {
        path: 'dashboard',
        name: 'Dashboard',
        component: () => import('../views/Dashboard.vue'),
        meta: { title: '仪表盘', icon: 'DataBoard' },
      },
      {
        path: 'trace',
        name: 'AgentTrace',
        component: () => import('../views/AgentTrace.vue'),
        meta: { title: 'Agent Trace', icon: 'Connection' },
      },
      {
        path: 'evaluation',
        name: 'Evaluation',
        component: () => import('../views/Evaluation.vue'),
        meta: { title: '评测分析', icon: 'TrendCharts' },
      },
      {
        path: 'knowledge',
        name: 'Knowledge',
        component: () => import('../views/Knowledge.vue'),
        meta: { title: '知识库', icon: 'Document' },
      },
      {
        path: 'feedback',
        name: 'Feedback',
        component: () => import('../views/Feedback.vue'),
        meta: { title: '用户反馈', icon: 'ChatLineSquare' },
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

  // 已登录用户访问登录/注册页 → 跳转首页
  if (token && to.meta.guest) {
    next('/dashboard')
    return
  }

  // 未登录用户访问需要认证的页面 → 跳转登录
  // guest 标记的页面 /chat（自带登录）允许通过
  if (!token && !to.meta.guest && to.path !== '/chat') {
    next('/login')
    return
  }

  next()
})

export default router
