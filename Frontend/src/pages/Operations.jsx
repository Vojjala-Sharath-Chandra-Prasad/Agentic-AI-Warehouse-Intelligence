import { useState } from 'react'
import Dialog from '../components/common/Dialog'
import Editor from '../components/forms/Editor'
import Records from '../components/tables/Records'
import { useWorkspace } from '../context/workspace'
import RecordDialog from './warehouse/RecordDialog'
import OrderActions from './supplier/OrderActions'

const groups = { requests: 'plans', catalog: 'products', incoming: 'orders', deliveries: 'orders', transactions: 'orders' }

const name = { key: 'name', label: 'Name' }
const price = { key: 'price', label: 'Unit price (INR)', min: 0.01, step: 0.01 }
const forms = {
  products: ['Add product', 'SKU', [name, price, { key: 'available', label: 'Available units', min: 0 }]],
}

export default function Operations({ page, title }) {
  const { data, role, save } = useWorkspace()
  const [edit, setEdit] = useState(null)
  const [review, setReview] = useState(null)
  const type = groups[page] || page
  let rows = data[type]
  if (page === 'incoming') rows = rows.filter(r => r.status === 'Pending')
  if (page === 'orders') rows = rows.filter(r => r.status !== 'Pending')
  if (page === 'deliveries') rows = rows.filter(r => ['Dispatched', 'Delivered'].includes(r.status))
  if (page === 'transactions') rows = rows.filter(r => r.status === 'Delivered')

  const form = role === 'company' ? null : forms[page]
  function submit(values) {
    if (values.name && rows.some(row => row.id !== edit.id && row.name.toLowerCase() === values.name.toLowerCase())) {
      return 'That name is already in use.'
    }
    const initial = { id: form[1] + '-D' + (rows.length + 1) }
    save(type, { ...initial, ...edit, ...values }, page)
    setEdit(null)
  }

  function action(row) {
    if (page === 'requests') return <button className="text-action" onClick={() => setReview(row)}>Details</button>
    if (type === 'orders' && role === 'supplier') return <OrderActions page={page} row={row} />
    return <button className="text-action" onClick={() => setEdit(row)}>Edit</button>
  }
  const interactive = form || ['requests', 'orders', 'incoming', 'deliveries'].includes(page)
  return <>
    {page === 'transactions' && <p className="muted">Delivered order values in INR. Payment settlement is not tracked.</p>}
    <Records type={type} title={title} rows={rows} action={interactive ? action : null}
      tools={form && <button className="primary" onClick={() => setEdit({})}>+ {form[0]}</button>} />
    {edit && <Dialog title={edit.id ? 'Edit ' + edit.id : form[0]} close={() => setEdit(null)}>
      <p className="muted">Preview only. Changes reset on reload.</p>
      <Editor initial={edit} button="Save preview" submit={submit}
        fields={form[2].filter(field => !(edit.id && ['products', 'suppliers'].includes(type) && field.key === 'name'))} />
    </Dialog>}
    {review && <RecordDialog row={review} close={() => setReview(null)} />}
  </>
}
