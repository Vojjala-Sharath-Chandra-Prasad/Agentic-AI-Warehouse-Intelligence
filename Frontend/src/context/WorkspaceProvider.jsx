import { useState } from 'react'
import { Outlet } from 'react-router-dom'
import { useAuth } from './auth'
import { WorkspaceContext } from './workspace'
import { previewRecords } from '../preview/records'
import { portalPath } from '../routes/portals'
import useOperations from '../hooks/useOperations'

export default function WorkspaceProvider() {
  const { user, signedIn, welcomeMessage } = useAuth()
  const { role } = user
  const [preview, setPreview] = useState(() => role === 'supplier' ? previewRecords(role) : {})
  const [history, setHistory] = useState([])
  const [message, setMessage] = useState(
    welcomeMessage || (signedIn ? 'Signed in successfully. Welcome, ' + user.full_name + '.' : '')
  )
  const [organization, setOrganization] = useState(user.organization_name || '')
  const [compact, setCompact] = useState(false)
  const [alerts, setAlerts] = useState(true)
  const { records, ...operations } = useOperations(role, setMessage)
  const data = { ...preview, ...records }
  const href = page => portalPath(role, page)
  const activity = records?.activity ?? [...history,
    ...(data.proposals || []).filter(p => p.status === 'For review').map(p => ({
      label: 'New proposal for request #' + p.request, detail: p.provider, page: 'my-warehouses?tab=proposals',
    })), ...(data.plans || data.orders || []).map(row => ({
    label: row.id + ' · ' + row.status,
    detail: (row.product || row.city) + ' · ' + row.date,
    page: data.plans ? 'my-warehouses?tab=requests' : row.status === 'Pending' ? 'incoming' : 'orders',
  }))]

  function update(type, rows) {
    setPreview(previous => ({ ...previous, [type]: rows }))
  }
  function save(type, row, page) {
    const rows = preview[type]
    const existing = rows.some(item => item.id === row.id)
    update(type, existing ? rows.map(item => item.id === row.id ? row : item) : [row, ...rows])
    const label = row.id + ' · ' + (row.status || (existing ? 'Updated' : 'Added'))
    setHistory(previous => [{ label, detail: (row.name || row.product || row.city) + ' · Just now', page }, ...previous])
    setMessage('Preview updated · ' + label)
  }

  return (
    <WorkspaceContext.Provider value={{ role, href, data, save, update, activity, message, setMessage,
      ready: role === 'supplier' || Boolean(records), ...operations,
      organization, setOrganization, compact, setCompact, alerts, setAlerts }}>
      <Outlet />
    </WorkspaceContext.Provider>
  )
}
