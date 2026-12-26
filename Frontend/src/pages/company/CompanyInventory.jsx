import { useCallback, useEffect, useState } from 'react'
import { AlertTriangle, Boxes, PackageCheck, PackageX, Pencil, Plus, RefreshCw, Search } from 'lucide-react'
import Dialog from '../../components/common/Dialog'
import { Badge } from '../../components/tables/Records'
import { companyApi } from '../../services/company'
import { number } from '../../utils/format'
import '../warehouse/inventory.css'

const EMPTY_ADD = {
  facility_id: '',
  product_name: '',
  sku: '',
  category: 'General',
  quantity: '50',
  reserved_quantity: '0',
  min_stock_level: '10',
  reorder_level: '20',
  reorder_quantity: '50',
}

export default function CompanyInventory() {
  const [payload, setPayload] = useState({
    items: [],
    summary: { total_products: 0, available_stock: 0, low_stock_items: 0, out_of_stock_items: 0 },
    categories: [],
    warehouses: [],
  })
  const [query, setQuery] = useState('')
  const [category, setCategory] = useState('')
  const [status, setStatus] = useState('')
  const [warehouseId, setWarehouseId] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [addOpen, setAddOpen] = useState(false)
  const [addForm, setAddForm] = useState(EMPTY_ADD)
  const [editItem, setEditItem] = useState(null)
  const [editForm, setEditForm] = useState({})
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
      if (warehouseId) params.warehouse_id = Number(warehouseId)
      const res = await companyApi.inventory(params, signal)
      if (!signal?.aborted) {
        setPayload(res.data)
      }
    } catch (err) {
      if (!signal?.aborted) {
        setError(err.response?.data?.detail || 'Could not load company inventory.')
      }
    } finally {
      if (!signal?.aborted) setLoading(false)
    }
  }, [query, category, status, warehouseId])

  useEffect(() => {
    const controller = new AbortController()
    const timer = window.setTimeout(() => void load(controller.signal), 120)
    return () => {
      window.clearTimeout(timer)
      controller.abort()
    }
  }, [load])

  async function submitAdd(e) {
    e.preventDefault()
    if (busy) return
    setModalError('')
    setBusy(true)
    try {
      const qty = Number.parseInt(addForm.quantity, 10)
      const resv = Number.parseInt(addForm.reserved_quantity || '0', 10)
      if (resv > qty) {
        setModalError('Reserved quantity cannot exceed quantity on hand.')
        setBusy(false)
        return
      }
      await companyApi.createInventory({
        facility_id: Number(addForm.facility_id),
        product_name: addForm.product_name.trim(),
        sku: addForm.sku.trim() || null,
        category: addForm.category.trim() || 'General',
        quantity: qty,
        reserved_quantity: resv,
        min_stock_level: Number.parseInt(addForm.min_stock_level || '10', 10),
        reorder_level: Number.parseInt(addForm.reorder_level || '20', 10),
        reorder_quantity: Math.max(1, Number.parseInt(addForm.reorder_quantity || '50', 10)),
      })
      setNotice(`Added "${addForm.product_name.trim()}" to assigned warehouse inventory.`)
      setAddOpen(false)
      setAddForm(EMPTY_ADD)
      await load()
    } catch (err) {
      setModalError(err.response?.data?.detail || 'Could not add inventory record.')
    } finally {
      setBusy(false)
    }
  }

  async function submitEdit(e) {
    e.preventDefault()
    if (!editItem || busy) return
    setModalError('')
    setBusy(true)
    try {
      const qty = Number.parseInt(editForm.quantity, 10)
      const resv = Number.parseInt(editForm.reserved_quantity, 10)
      if (resv > qty) {
        setModalError('Reserved quantity cannot exceed quantity on hand.')
        setBusy(false)
        return
      }
      await companyApi.updateInventory(editItem.id, {
        quantity: qty,
        reserved_quantity: resv,
        min_stock_level: Number.parseInt(editForm.min_stock_level, 10),
        reorder_level: Number.parseInt(editForm.reorder_level, 10),
        reorder_quantity: Math.max(1, Number.parseInt(editForm.reorder_quantity, 10)),
        reason: editForm.reason?.trim() || 'Updated via Company Inventory portal',
      })
      setNotice(`Updated stock settings for "${editItem.name}".`)
      setEditItem(null)
      await load()
    } catch (err) {
      setModalError(err.response?.data?.detail || 'Could not update inventory record.')
    } finally {
      setBusy(false)
    }
  }

  const { summary, items, categories, warehouses } = payload

  return (
    <div className="m8-shell">
      <div className="wh-stats">
        <div className="surface wh-stat">
          <div><span><Boxes size={19} /></span></div>
          <h2>Total Products</h2>
          <strong>{number(summary.total_products)}</strong>
          <small>SKUs across assigned warehouses</small>
        </div>
        <div className="surface wh-stat">
          <div><span><PackageCheck size={19} /></span></div>
          <h2>Available Stock</h2>
          <strong>{number(summary.available_stock)}</strong>
          <small>Unreserved units ready for dispatch</small>
        </div>
        <div className="surface wh-stat">
          <div><span><AlertTriangle size={19} /></span></div>
          <h2>Low Stock Items</h2>
          <strong>{number(summary.low_stock_items)}</strong>
          <small>At or below reorder threshold</small>
        </div>
        <div className="surface wh-stat">
          <div><span><PackageX size={19} /></span></div>
          <h2>Out of Stock Items</h2>
          <strong>{number(summary.out_of_stock_items)}</strong>
          <small>Zero available stock remaining</small>
        </div>
      </div>

      {(summary.low_stock_items > 0 || summary.out_of_stock_items > 0) && (
        <div className="surface padded" role="status" style={{ borderLeft: '4px solid #d97706' }}>
          <strong>
            <AlertTriangle size={15} style={{ display: 'inline', marginRight: 6, color: '#d97706' }} />
            Stock Alerts Active: {summary.out_of_stock_items} out of stock · {summary.low_stock_items} low stock
          </strong>
          <p className="muted" style={{ margin: '4px 0 0' }}>Filter by stock status below to inspect items requiring replenishment.</p>
        </div>
      )}

      {error && <p className="auth-error" role="alert">{error}</p>}
      {notice && <p className="notice" role="status">{notice}</p>}

      <section className="surface records" aria-label="Company inventory table">
        <div className="surface-head" style={{ flexWrap: 'wrap', gap: 10 }}>
          <div>
            <h2>Assigned Warehouse Inventory ({items.length})</h2>
            <small>Scoped strictly to warehouses assigned to your company</small>
          </div>
          <div className="filters" style={{ flexWrap: 'wrap', gap: 8 }}>
            <label>
              <Search size={15} />
              <input
                type="search"
                aria-label="Search inventory products"
                placeholder="Search SKU, product or warehouse…"
                value={query}
                onChange={e => setQuery(e.target.value)}
              />
            </label>
            <select aria-label="Filter by category" value={category} onChange={e => setCategory(e.target.value)}>
              <option value="">All categories</option>
              {categories.map(c => <option key={c} value={c}>{c}</option>)}
            </select>
            <select aria-label="Filter by stock status" value={status} onChange={e => setStatus(e.target.value)}>
              <option value="">All statuses</option>
              <option value="Healthy">Healthy</option>
              <option value="Low stock">Low stock</option>
              <option value="Out of stock">Out of stock</option>
            </select>
            {warehouses.length > 0 && (
              <select aria-label="Filter by warehouse" value={warehouseId} onChange={e => setWarehouseId(e.target.value)}>
                <option value="">All warehouses</option>
                {warehouses.map(w => <option key={w.id} value={w.id}>{w.name}</option>)}
              </select>
            )}
            <button type="button" className="m8-btn" onClick={() => void load()} disabled={loading}>
              <RefreshCw size={14} /> Refresh
            </button>
            <button
              type="button"
              className="primary"
              disabled={!warehouses.length}
              title={!warehouses.length ? 'Accept a warehouse proposal first to add inventory' : undefined}
              onClick={() => {
                setModalError('')
                setAddForm({ ...EMPTY_ADD, facility_id: String(warehouses[0]?.id || '') })
                setAddOpen(true)
              }}
            >
              <Plus size={15} /> Add Inventory
            </button>
          </div>
        </div>

        {loading && !items.length ? (
          <p className="padded" role="status">Loading inventory records…</p>
        ) : items.length ? (
          <div className="scroll-table">
            <table>
              <thead>
                <tr>
                  <th>Product ID / SKU</th>
                  <th>Product Name</th>
                  <th>Category</th>
                  <th>Warehouse</th>
                  <th>Available Stock</th>
                  <th>On Hand (Reserved)</th>
                  <th>Min Level</th>
                  <th>Status</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {items.map(row => (
                  <tr key={row.id}>
                    <td>
                      <strong>#{row.product_id ?? row.id}</strong>
                      <div className="muted" style={{ fontSize: 12 }}>{row.sku}</div>
                    </td>
                    <td><strong>{row.name}</strong></td>
                    <td>{row.category}</td>
                    <td>{row.warehouse_name}<div className="muted" style={{ fontSize: 12 }}>{row.warehouse_city}</div></td>
                    <td><strong>{number(row.available_quantity)}</strong> {row.unit}</td>
                    <td>{number(row.quantity_on_hand)} ({number(row.reserved_quantity)})</td>
                    <td>{number(row.min_stock_level)}</td>
                    <td><Badge value={row.status} /></td>
                    <td>
                      <button
                        type="button"
                        className="text-action"
                        onClick={() => {
                          setModalError('')
                          setEditItem(row)
                          setEditForm({
                            quantity: String(row.quantity_on_hand),
                            reserved_quantity: String(row.reserved_quantity),
                            min_stock_level: String(row.min_stock_level),
                            reorder_level: String(row.reorder_level),
                            reorder_quantity: String(row.reorder_quantity),
                            reason: '',
                          })
                        }}
                      >
                        <Pencil size={13} /> Edit
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="empty">
            <Boxes />
            <p>{warehouses.length ? 'No inventory items match your filters.' : 'No assigned warehouses yet. Accept a warehouse proposal in My Warehouses to manage inventory.'}</p>
          </div>
        )}
      </section>

      {addOpen && (
        <Dialog title="Add Inventory Record" close={() => !busy && setAddOpen(false)}>
          <form className="editor" onSubmit={submitAdd}>
            <label>Assigned Warehouse
              <select required value={addForm.facility_id} onChange={e => setAddForm({ ...addForm, facility_id: e.target.value })}>
                {warehouses.map(w => <option key={w.id} value={w.id}>{w.name} ({w.city})</option>)}
              </select>
            </label>
            <label>Product Name
              <input required minLength={2} maxLength={120} value={addForm.product_name} onChange={e => setAddForm({ ...addForm, product_name: e.target.value })} placeholder="e.g. Corrugated Shipping Boxes" />
            </label>
            <label>SKU (optional)
              <input maxLength={40} value={addForm.sku} onChange={e => setAddForm({ ...addForm, sku: e.target.value })} placeholder="e.g. SKU-CO-101" />
            </label>
            <label>Category
              <input required minLength={2} maxLength={100} value={addForm.category} onChange={e => setAddForm({ ...addForm, category: e.target.value })} />
            </label>
            <label>Quantity on Hand
              <input type="number" min="0" required value={addForm.quantity} onChange={e => setAddForm({ ...addForm, quantity: e.target.value })} />
            </label>
            <label>Reserved Quantity
              <input type="number" min="0" required value={addForm.reserved_quantity} onChange={e => setAddForm({ ...addForm, reserved_quantity: e.target.value })} />
            </label>
            <label>Minimum Stock Level
              <input type="number" min="0" required value={addForm.min_stock_level} onChange={e => setAddForm({ ...addForm, min_stock_level: e.target.value })} />
            </label>
            <label>Reorder Level
              <input type="number" min="0" required value={addForm.reorder_level} onChange={e => setAddForm({ ...addForm, reorder_level: e.target.value })} />
            </label>
            {modalError && <p className="auth-error" role="alert">{modalError}</p>}
            <button type="submit" className="primary" disabled={busy}>{busy ? 'Saving…' : 'Save Inventory'}</button>
          </form>
        </Dialog>
      )}

      {editItem && (
        <Dialog title={`Update Inventory · ${editItem.name}`} close={() => !busy && setEditItem(null)}>
          <form className="editor" onSubmit={submitEdit}>
            <label>Quantity on Hand
              <input type="number" min="0" required value={editForm.quantity} onChange={e => setEditForm({ ...editForm, quantity: e.target.value })} />
            </label>
            <label>Reserved Quantity
              <input type="number" min="0" required value={editForm.reserved_quantity} onChange={e => setEditForm({ ...editForm, reserved_quantity: e.target.value })} />
            </label>
            <label>Minimum Stock Level
              <input type="number" min="0" required value={editForm.min_stock_level} onChange={e => setEditForm({ ...editForm, min_stock_level: e.target.value })} />
            </label>
            <label>Reorder Level
              <input type="number" min="0" required value={editForm.reorder_level} onChange={e => setEditForm({ ...editForm, reorder_level: e.target.value })} />
            </label>
            <label>Update Reason
              <input maxLength={200} value={editForm.reason} onChange={e => setEditForm({ ...editForm, reason: e.target.value })} placeholder="Cycle count reconciliation" />
            </label>
            {modalError && <p className="auth-error" role="alert">{modalError}</p>}
            <button type="submit" className="primary" disabled={busy}>{busy ? 'Updating…' : 'Save Changes'}</button>
          </form>
        </Dialog>
      )}
    </div>
  )
}
