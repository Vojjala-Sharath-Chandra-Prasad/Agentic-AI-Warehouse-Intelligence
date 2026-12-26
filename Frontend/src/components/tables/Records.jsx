import { useState } from 'react'
import { Search, Inbox } from 'lucide-react'
import { useWorkspace } from '../../context/workspace'
import { money, number, stockStatus, units, utilization } from '../../utils/format'

const columns = {
  plans: [['id', 'Request'], ['company', 'Company'], ['city', 'Location'], ['capacity', 'Required', units], ['storage', 'Storage'], ['date', 'Submitted'], ['status', 'Status']],
  facilities: [['id', 'Code'], ['name', 'Facility'], ['capacity', 'Capacity', units], ['used', 'Occupied', units], ['rate', 'Utilization', (_, row) => utilization(row)]],
  inventory: [['id', 'SKU'], ['name', 'Item'], ['city', 'Warehouse'], ['quantity', 'On hand', number], ['reorder', 'Reorder at', number], ['status', 'Status']],
  suppliers: [['id', 'Supplier ID'], ['name', 'Supplier'], ['category', 'Category'], ['city', 'City'], ['status', 'Status']],
  products: [['id', 'SKU'], ['name', 'Product'], ['price', 'Unit price', money], ['available', 'Available', number], ['status', 'Status']],
  orders: [['id', 'Request'], ['product', 'Product'], ['destination', 'Destination'], ['quantity', 'Units', number], ['amount', 'Value', (_, row) => money(row.quantity * row.price)], ['date', 'Requested'], ['status', 'Status']],
  assignments: [['id', 'Code'], ['name', 'Facility'], ['provider', 'Provider'], ['city', 'Location'], ['capacity', 'Reserved', units], ['requests', 'Requests', ids => ids.join(', ')]],
}

function statusOf(type, row) {
  if (type === 'inventory') return stockStatus(row)
  if (type === 'products') return row.available ? 'Available' : 'Out of stock'
  return row.status
}

export function Badge({ value }) {
  const color = ['Active', 'Approved', 'Available', 'Delivered', 'In stock', 'Accepted', 'Received'].includes(value) ? 'good'
    : ['Rejected', 'Cancelled', 'Declined', 'Out of stock'].includes(value) ? 'bad'
    : ['Low stock', 'Pending', 'For review', 'Packing'].includes(value) ? 'warn' : 'info'
  return <span className={'badge ' + color}>{value}</span>
}

export default function Records({ type, rows, title, compact, action, tools }) {
  const { role, data: workspace } = useWorkspace()
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState('')
  const data = rows.map(row => ({ ...row, status: statusOf(type, row) }))
  const statuses = [...new Set(data.map(row => row.status).filter(Boolean))]
  const visible = data.filter(row =>
    (!filter || row.status === filter) &&
    Object.values(row).join(' ').toLowerCase().includes(query.trim().toLowerCase()))
  const assigned = type === 'facilities' && role === 'company'
  const empty = assigned ? 'Accept a warehouse proposal to see your assigned space here.'
    : role === 'company' && type === 'inventory' ? 'Your provider has not recorded any stock for your assignments yet.'
    : 'No records in this view yet.'
  const fields = columns[assigned ? 'assignments' : type].filter(([key]) => !(key === 'company' && role === 'company')
    && !(compact && ['storage', 'date', 'quantity'].includes(key)))
  if (type === 'plans' && role === 'company') fields.splice(1, 0, ['provider', 'Provider'])
  if (type === 'plans' && !compact) {
    const offers = new Map(workspace.proposals?.map(p => [p.request, p.status]))
    fields.push(['proposal', 'Proposal', (_, row) => row.proposal?.status || offers.get(row.id) || '—'])
  }
  if (role === 'warehouse' && type === 'facilities') fields.splice(2, 0, ['city', 'Location'])
  if (role === 'warehouse' && type === 'suppliers') fields.pop()

  return (
    <section className="surface records">
      <div className="surface-head">
        <h2>{title}</h2>
        {tools}
        {!compact && <div className="filters">
          <label><Search size={16} /><input type="search" aria-label="Filter records" placeholder="Filter records" value={query} onChange={e => setQuery(e.target.value)} /></label>
          {(statuses.length > 0 || filter) && <select aria-label="Status" value={filter} onChange={e => setFilter(e.target.value)}>
            <option value="">All statuses</option>
            {[...new Set([...statuses, filter].filter(Boolean))].map(s => <option key={s}>{s}</option>)}
          </select>}
        </div>}
      </div>
      {visible.length ? <div className="scroll-table">
        <table>
          <thead><tr>{fields.map(([key, label]) => <th key={key}>{label}</th>)}{action && <th>Action</th>}</tr></thead>
          <tbody>{visible.map(row => <tr key={row.id}>
            {fields.map(([key, label, format]) => <td key={key} data-label={label} title={String(row[key] ?? '')}>
              {key === 'status' ? <Badge value={row.status} /> : format ? format(row[key], row) : row[key]}
            </td>)}
            {action && <td data-label="Action">{action(row)}</td>}
          </tr>)}</tbody>
        </table>
      </div> : <div className="empty"><Inbox />{filter || query ? 'No matches. Try another filter.' : empty}</div>}
    </section>
  )
}
