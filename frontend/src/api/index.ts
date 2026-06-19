import axios from 'axios'

const api = axios.create({
  baseURL: 'http://localhost:8000/api',
  timeout: 30000,
})

api.interceptors.response.use(
  (res) => {
    if (res.data.code !== 0) console.warn(`API: ${res.data.message}`)
    return res
  },
  (err) => {
    console.error('API error:', err.message)
    return Promise.reject(err)
  }
)

export default api
