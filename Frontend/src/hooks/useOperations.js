import { useCallback, useEffect, useRef, useState } from 'react'
import { companyApi } from '../services/company'
import { warehouseApi } from '../services/warehouse'

// Supplier data stays in the local preview until an API is available.
const sources = { warehouse: warehouseApi.dashboard, company: companyApi.requests }

export default function useOperations(role, setMessage) {
  const [records, setRecords] = useState(null)
  const [problem, setProblem] = useState('')
  const [loading, setLoading] = useState(false)
  const current = useRef(null)
  const source = sources[role]

  const refresh = useCallback(async () => {
    if (!source) return
    current.current?.abort()
    const controller = new AbortController()
    current.current = controller
    setLoading(true)
    try {
      const { data } = await source(controller.signal)
      if (controller.signal.aborted) return
      const required = role === 'warehouse'
        ? ['facilities', 'plans', 'inventory', 'suppliers', 'movement', 'activity']
        : ['providers', 'plans', 'proposals', 'facilities', 'inventory']
      if (!data?.centres || !required.every(key => Array.isArray(data?.[key]))) throw new Error('Invalid response')
      setRecords(data)
      setProblem('')
    } catch (error) {
      if (controller.signal.aborted) return
      if (error.response?.status === 401) {
        window.location.reload()
        return
      }
      setProblem('Could not refresh operations. Check your connection and retry.')
    } finally {
      if (!controller.signal.aborted) setLoading(false)
    }
  }, [role, source])

  useEffect(() => {
    if (!source) return
    const onFocus = () => { if (!document.hidden) refresh() }
    const start = window.setTimeout(refresh, 0)
    const interval = window.setInterval(onFocus, 60000)
    window.addEventListener('focus', onFocus)
    return () => {
      current.current?.abort()
      window.clearTimeout(start)
      window.clearInterval(interval)
      window.removeEventListener('focus', onFocus)
    }
  }, [source, refresh])

  async function commit(request, message) {
    const result = await request
    if (result.status !== 204) throw new Error('Save not confirmed')
    setMessage(message)
    await refresh()
  }

  return { records, problem, loading, refresh, commit }
}
