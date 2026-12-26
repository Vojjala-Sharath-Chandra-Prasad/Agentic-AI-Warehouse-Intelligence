import axios from 'axios'

// Keep the development API and browser on the same site for strict cookies.
const baseURL = new URL(import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000/api/v1', window.location.origin)
const loopback = ['localhost', '127.0.0.1']
if (
  import.meta.env.DEV &&
  loopback.includes(baseURL.hostname) &&
  loopback.includes(window.location.hostname) &&
  (!baseURL.port || baseURL.port === '8000')
) {
  baseURL.protocol = window.location.protocol
  baseURL.host = window.location.host
} else if (loopback.includes(baseURL.hostname) && loopback.includes(window.location.hostname)) {
  baseURL.hostname = window.location.hostname
}

const api = axios.create({
  baseURL: baseURL.href,
  withCredentials: true,
  timeout: 15000,
  headers: {
    'Content-Type': 'application/json',
  },
})

api.interceptors.request.use(config => {
  config.headers = config.headers || {}
  if (!config.headers.Accept) config.headers.Accept = 'application/json'
  return config
})

api.interceptors.response.use(
  response => response,
  error => {
    const status = error?.response?.status
    const url = String(error?.config?.url || '')
    if (status === 401 && !url.includes('/auth/')) {
      window.dispatchEvent(new CustomEvent('auth:expired'))
    }
    return Promise.reject(error)
  }
)

export const getSystemHealth = async () => {
  const response = await api.get('/health')
  return response.data
}

export default api
