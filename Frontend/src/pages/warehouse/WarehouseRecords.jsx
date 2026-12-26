import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Plus } from 'lucide-react'
import Dialog from '../../components/common/Dialog'
import Editor from '../../components/forms/Editor'
import Records from '../../components/tables/Records'
import { useWorkspace } from '../../context/workspace'
import { warehouseApi } from '../../services/warehouse'
import RecordDialog from './RecordDialog'
import { checks } from './checks'

const name = { key: 'name', label: 'Name', maxLength: 160 }
const city = { key: 'city', label: 'City', maxLength: 100 }
const space = { key: 'capacity', label: 'Space (m²)', min: 0.01, step: 0.01, max: 9999999999.99 }
const quantity = { key: 'quantity', label: 'Units', min: 1 }

export default function WarehouseRecords({ page, title }) {
  const { data, commit, href } = useWorkspace()
  const [edit, setEdit] = useState(null)
  const [selected, setSelected] = useState(null)
  const facility = { key: 'facility_id', label: 'Warehouse', options: data.facilities || [] }
  const assignments = (data.plans || []).filter(p => p.proposal?.status === 'Accepted').map(p => ({
    id: p.proposal.id, name: p.company + ' · Request #' + p.id + ' · ' + (p.proposal.analysis?.sites?.[0]?.name || 'Facility'),
  }))
  const stockFields = [facility]
  if (assignments.length) stockFields.push({
    key: 'proposal_id', label: 'Customer assignment', options: [{ id: 'none', name: 'Internal stock' }, ...assignments],
  })
  const forms = {
    facilities: ['Add warehouse', [name, { ...city, label: 'Location', maxLength: 500 }, space,
      { ...space, key: 'used', label: 'Occupied area (m²)', min: 0 }]],
    inventory: ['Add stock item', [{ ...name, maxLength: 120 }, ...(!edit?.id ? stockFields : []),
      { ...quantity, min: 0 }, { key: 'reorder', label: 'Reorder at', min: 0 }]],
    suppliers: ['Add supplier', [name, city, { key: 'category', label: 'Product category' }]],
    requests: ['Record request', [{ ...name, key: 'company', label: 'Company name' },
      { key: 'service', label: 'Service', options: ['Warehouse establishment', 'AI location planning'] },
      city, space, { key: 'storage', label: 'Storage type', options: ['Ambient', 'Cold storage', 'Industrial'] },
      { key: 'notes', label: 'Requirements', multiline: true }]],
  }
  const [button, fields] = forms[page]
  const type = page === 'requests' ? 'plans' : page
  const [params] = useSearchParams()
  const check = params.get('attention') === '1' && checks[page]
  const rawRows = data[type] || []
  const rows = check ? rawRows.filter(check.matches) : rawRows
  const statusPage = page === 'requests'
  const needsFacility = page === 'inventory' && !(data.facilities || []).length

  async function submit(values) {
    if (values.used > values.capacity) return 'Occupied area cannot exceed capacity.'
    if (page === 'inventory' && edit.id) {
      values.facility_id = edit.facility_id
      values.proposal_id = edit.proposal_id
    }
    if (values.proposal_id === 'none') values.proposal_id = null
    await commit(warehouseApi.save(page, values, edit), title + ' updated')
    setEdit(null)
  }
  return <>
    {check && <div className="notice">{check.label}<Link className="text-action" to={href(page === 'facilities' ? 'nearby' : page)}>Show all</Link></div>}
    <Records type={type} rows={rows} title={title}
      action={row => <button className="text-action" onClick={() => statusPage ? setSelected(row) : setEdit(row)}>
        {statusPage ? 'Details' : 'Edit'}</button>}
      tools={page === 'facilities' ? <button className="primary" onClick={() => setEdit({ used: 0, proposal_id: 'none' })}><Plus size={16} />{button}</button>
        : needsFacility ? <Link className="primary" to={href('nearby')}>Add a warehouse first</Link>
        : <button className="primary" onClick={() => setEdit({ used: 0, proposal_id: 'none' })}><Plus size={16} />{button}</button>} />
    {edit && <Dialog title={edit.id ? 'Edit ' + edit.name : button} close={() => setEdit(null)}>
      {page === 'facilities' && <p className="muted">Occupied area includes accepted customer reservations.</p>}
      {page === 'inventory' && edit.proposal_id && edit.id && <p>{assignments.find(a => a.id === edit.proposal_id)?.name}</p>}
      <Editor fields={fields} initial={edit} button="Save" submit={submit} />
    </Dialog>}
    {selected && <RecordDialog row={selected} page={page} close={() => setSelected(null)} />}
  </>
}
