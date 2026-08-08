import axios from 'axios'

// 统一的 axios 实例：所有请求走 /api，由 Vite/Nginx 代理转发到后端。
// 自动携带 JWT token 进行认证。
const http = axios.create({
  baseURL: '/api',
  timeout: 10000,
})

// 请求拦截器：自动携带 JWT token
http.interceptors.request.use(config => {
  const token = localStorage.getItem('wealthagent_token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
}, error => Promise.reject(error))

// 响应拦截器：401 未认证时跳转登录页
http.interceptors.response.use(
  response => response,
  error => {
    if (error.response?.status === 401) {
      localStorage.removeItem('wealthagent_token')
      localStorage.removeItem('wealthagent_user')
      window.location.hash = '#/login'
    }
    return Promise.reject(error)
  },
)

export default http
