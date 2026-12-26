import { useCallback, useEffect, useState } from 'react'
import { CheckCircle2, Eye, Pencil, Plus, RefreshCw, Search, Tag, Users, XCircle } from 'lucide-react'
import Dialog from '../../components/common/Dialog'
import { Badge } from '../../components/tables/Records'
import { companyApi } from '../../services/company'
import { number } from '../../utils/format'
import '../warehouse/inventory.css'

const EMPTY_FORM = { name: '', city: '', address: '', category: 'Packaging' }

export default function CompanySuppliers() {
  const [payload, setPayload] = useState({
    items: [],
    summary: { total_suppliers: 0, active_suppliers: 0, inactive_suppliers: 0, by_category: [] },
    categories: [],
  })
  const [query, setQuery] = useState('')
  const [category, setCategory] = useState('')
  const [status, setStatus] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [selected, setSelected] = useState(null)
  const [formOpen, setFormOpen] = useState(false)
  const [editId, setEditId] = useState(null)
  const [form, setForm] = useState(EMPTY_FORM)
  const [busy, setBusy] = useState(false)
  const [modalError, setModalError] = useState('')

  const load = useCallback(async (signal) => {
    setLoading(true)
    setError('')
    try {
      const params = {}
      if (query.trim()) params.q = query.trim()
      if (category) params.category = category
      if (status) params.status = status
      const res = await companyApi.suppliers(params, signal)
      if (!signal?.aborted) setPayload(res.data)
    } catch (err) {
      if (!signal?.aborted) setError(err.response?.data?.detail || 'Could not load suppliers.')
    } finally {
      if (!signal?.aborted) setLoading(false)
    }
  }, [query, category, status])

  useEffect(() => {
    const controller = new AbortController()
    const timer = window.setTimeout(() => void load(controller.signal), 120)
    return () => {
      window.clearTimeout(timer)
      controller.abort()
    }
  }, [load])

  async function submitForm(e) {
    e.preventDefault()
    if (busy) return
    setBusy(true)
    setModalError('')
    try {
      const body = {
        name: form.name.trim(),
        city: form.city.trim(),
        address: form.address.trim() || null,
        category: form.category.trim(),
      }
      if (editId != null) {
        await companyApi.updateSupplier(editId, body)
        setNotice(`Updated supplier "${body.name}".`)
      } else {
        await companyApi.createSupplier(body)
        setNotice(`Added supplier "${body.name}" to your company directory.`)
      }
      setFormOpen(false)
      setEditId(null)
      setForm(EMPTY_FORM)
      await load()
    } catch (err) {
      setModalError(err.response?.data?.detail || 'Could not save supplier record.')
    } finally {
      setBusy(false)
    }
  }

  const { items, summary, categories } = payload

  return (
    <div className="m8-shell">
      <div className="wh-stats">
        <div className="surface wh-stat">
          <div><span><Users size={19} /></span></div>
          <h2>Total Suppliers</h2>
          <strong>{number(summary.total_suppliers)}</strong>
          <small>Connected &amp; directory suppliers</small>
        </div>
        <div className="surface wh-stat">
          <div><span><CheckCircle2 size={19} /></span></div>
          <h2>Active Suppliers</h2>
          <strong>{number(summary.active_suppliers)}</strong>
          <small>Available for sourcing &amp; orders</small>
        </div>
        <div className="surface wh-stat">
          <div><span><XCircle size={19} /></span></div>
          <h2>Inactive Suppliers</h2>
          <strong>{number(summary.inactive_suppliers)}</strong>
          <small>Paused or disabled profiles</small>
        </div>
        <div className="surface wh-stat">
          <div><span><Tag size={19} /></span></div>
          <h2>Categories</h2>
          <strong>{number(summary.by_category.length)}</strong>
          <small>{summary.by_category[0] ? `Top: ${summary.by_category[0].category}` : 'No categories yet'}</small>
        </div>
      </div>

      {error && <p className="auth-error" role="alert">{error}</p>}
      {notice && <p className="notice" role="status">{notice}</p>}

      <section className="surface records" aria-label="Company supplier management table">
        <div className="surface-head" style={{ flexWrap: 'wrap', gap: 10 }}>
          <div>
            <h2>Supplier Directory &amp; Orders ({items.length})</h2>
            <small>Company-authorized supplier records. Platform supplier logins remain independent.</small>
          </div>
          <div className="filters" style={{ flexWrap: 'wrap', gap: 8 }}>
            <label>
              <Search size={15} />
              <input
                type="search"
                aria-label="Search suppliers"
                placeholder="Search supplier, city or email…"
                value={query}
                onChange={e => setQuery(e.target.value)}
              />
            </label>
            <select aria-label="Filter suppliers by category" value={category} onChange={e => setCategory(e.target.value)}>
              <option value="">All categories</option>
              {categories.map(c => <option key={c} value={c}>{c}</option>)}
            </select>
            <select aria-label="Filter suppliers by status" value={status} onChange={e => setStatus(e.target.value)}>
              <option value="">All statuses</option>
              <option value="Active">Active</option>
              <option value="Inactive">Inactive</option>
            </select>
            <button type="button" className="m8-btn" onClick={() => void load()} disabled={loading}>
              <RefreshCw size={14} /> Refresh
            </button>
            <button
              type="button"
              className="primary"
              onClick={() => {
                setModalError('')
                setEditId(null)
                setForm(EMPTY_FORM)
                setFormOpen(true)
              }}
            >
              <Plus size={15} /> Add Supplier
            </button>
          </div>
        </div>

        {loading && !items.length ? (
          <p className="padded" role="status">Loading suppliers…</p>
        ) : items.length ? (
          <div className="scroll-table">
            <table>
              <thead>
                <tr>
                  <th>Supplier</th>
                  <th>Contact / Email</th>
                  <th>Category</th>
                  <th>Orders</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {items.map(s => (
                  <tr key={`${s.source}-${s.id}`}>
                    <td>
                      <strong>{s.name}</strong>
                      <div className="muted" style={{ fontSize: 12 }}>{s.city}{s.editable ? ' · Company record' : ''}</div>
                    </td>
                    <td>{s.contact_email || <span className="muted">Not listed</span>}</td>
                    <td>{s.category}</td>
                    <td>{number(s.order_count)} ({number(s.total_quantity)} units)</td>
                    <td><Badge value={s.status} /></td>
                    <td>
                      <div className="inline-actions">
                        <button type="button" className="text-action" onClick={() => setSelected(s)}>
                          <Eye size={13} /> Details
                        </button>
                        {s.editable && (
                          <button
                            type="button"
                            className="text-action"
                            onClick={() => {
                              setModalError('')
                              setEditId(s.id)
                              setForm({
                                name: s.name,
                                city: s.city,
                                address: s.address || '',
                                category: s.category,
                              })
                              setFormOpen(true)
                            }}
                          >
                            <Pencil size={13} /> Edit
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="empty"><Users /><p>No suppliers match your filters.</p></div>
        )}
      </section>

      {selected && (
        <Dialog title={`Supplier · ${selected.name}`} close={() => setSelected(null)}>
          <Badge value={selected.status} />
          <dl className="co-details" style={{ marginTop: 12 }}>
            <dt>Location</dt><dd>{selected.address || selected.city}</dd>
            <dt>Category</dt><dd>{selected.category}</dd>
            <dt>Business Email</dt><dd>{selected.contact_email || 'Not listed'}</dd>
            <dt>Catalog SKUs</dt><dd>{number(selected.catalog_count)}</dd>
            <dt>Company Orders</dt><dd>{number(selected.order_count)} ({number(selected.total_quantity)} units)</dd>
          </dl>
          <h3 style={{ fontSize: 14, fontWeight: 700, marginTop: 14 }}>Related Order History</h3>
          {(selected.orders || []).length ? (
            <div className="scroll-table" style={{ marginTop: 6 }}>
              <table>
                <thead><tr><th>Order ID</th><th>Product</th><th>Qty</th><th>Status</th></tr></thead>
                <tbody>
                  {selected.orders.map(o => (
                    <tr key={o.order_ref}>
                      <td><strong>{o.order_id}</strong></td>
                      <td>{o.product_name}</td>
                      <td>{number(o.quantity)}</td>
                      <td><Badge value={o.status} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="muted" style={{ marginTop: 6 }}>No orders placed with this supplier for your assigned warehouses yet.</p>
          )}
        </Dialog>
      )}

      {formOpen && (
        <Dialog title={editId != null ? 'Edit Supplier Record' : 'Register Company Supplier'} close={() => !busy && setFormOpen(false)}>
          <form className="editor" onSubmit={submitForm}>
            <label>Supplier Name
              <input required minLength={2} maxLength={160} value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} placeholder="e.g. Deccan Packaging Works" />
            </label>
            <label>City
              <input required minLength={2} maxLength={100} value={form.city} onChange={e => setForm({ ...form, city: e.target.value })} placeholder="e.g. Hyderabad" />
            </label>
            <label>Address (optional)
              <input maxLength={255} value={form.address} onChange={e => setForm({ ...form, address: e.target.value })} placeholder="Industrial estate, city, state" />
            </label>
            <label>Product Category
              <input required minLength={2} maxLength={100} value={form.category} onChange={e => setForm({ ...form, category: e.target.value })} placeholder="e.g. Packaging, Cold Chain" />
            </label>
            {modalError && <p className="auth-error" role="alert">{modalError}</p>}
            <button type="submit" className="primary" disabled={busy}>{busy ? 'Saving…' : editId != null ? 'Update Supplier' : 'Save Supplier'}</button>
          </form>
        </Dialog>
      )}
    </div>
  )
}
