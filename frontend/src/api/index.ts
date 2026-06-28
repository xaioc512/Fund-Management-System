import axios from 'axios'

const api = axios.create({
  baseURL: '/api',
  timeout: 30000,
})

// JWT token injection
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

api.interceptors.response.use(
  (res) => {
    if (res.data.code !== 0) console.warn(`API: ${res.data.message}`)
    return res
  },
  (err) => {
    if (err.response?.status === 401) {
      localStorage.removeItem('token')
      localStorage.removeItem('username')
      window.location.href = '/login'
    }
    console.error('API error:', err.message)
    return Promise.reject(err)
  }
)

export default api
