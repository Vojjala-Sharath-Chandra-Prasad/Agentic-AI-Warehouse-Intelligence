import { useState } from 'react'
import { X } from 'lucide-react'
import { money, number } from '../../utils/format'

export function ProductModal({ initial, onClose, onSave, busy, serverError }) {
  const [form, setForm] = useState({
    sku: initial?.sku || '',
    name: initial?.name || '',
    category: initial?.category || 'Packaging',
    description: initial?.description || '',
    length_cm: String(initial?.length_cm ?? '25.00'),
    width_cm: String(initial?.width_cm ?? '20.00'),
    height_cm: String(initial?.height_cm ?? '15.00'),
    weight_kg: String(initial?.weight_kg ?? '1.50'),
    unit: initial?.unit || 'Units',
    unit_price_inr: String(initial?.unit_price_inr ?? '0.00'),
    status: initial?.status || 'Active',
  })
  const [err, setErr] = useState('')

  function submit(e) {
    e.preventDefault()
    if (!form.sku.trim() || !form.name.trim() || !form.category.trim()) {
      setErr('SKU, Product Name, and Category are required.')
      return
    }
    const payload = {
      sku: form.sku.trim(),
      name: form.name.trim(),
      category: form.category.trim(),
      unit: form.unit.trim() || 'Units',
      length_cm: Number(form.length_cm || 10).toFixed(2),
      width_cm: Number(form.width_cm || 10).toFixed(2),
      height_cm: Number(form.height_cm || 10).toFixed(2),
      weight_kg: Number(form.weight_kg || 1).toFixed(2),
      unit_price_inr: Number(form.unit_price_inr || 0).toFixed(2),
      status: form.status,
    }
    if (form.description.trim()) payload.description = form.description.trim()
    onSave(payload)
  }

  return (
    <div className="m8-modal-backdrop" role="presentation">
      <div className="m8-modal" role="dialog" aria-modal="true" aria-label={initial ? 'Edit Product' : 'Add Product'}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14 }}>
          <h2 style={{ fontSize: 17, fontWeight: 800 }}>{initial ? 'Edit Product' : 'Add Warehouse Product'}</h2>
          <button type="button" className="m8-btn" aria-label="Close modal" onClick={onClose}><X size={16} /></button>
        </div>
        {(err || serverError) && <p className="auth-error" role="alert">{err || serverError}</p>}
        <form onSubmit={submit} className="m8-form-grid">
          <label className="m8-field">SKU
            <input required value={form.sku} onChange={e => setForm({ ...form, sku: e.target.value })} placeholder="SKU-IND-201" />
          </label>
          <label className="m8-field">Product Name
            <input required value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} placeholder="Corrugated Master Cartons" />
          </label>
          <label className="m8-field">Category
            <input required value={form.category} onChange={e => setForm({ ...form, category: e.target.value })} placeholder="Packaging" />
          </label>
          <label className="m8-field">Unit Price (INR)
            <input type="number" step="0.01" min="0" value={form.unit_price_inr} onChange={e => setForm({ ...form, unit_price_inr: e.target.value })} />
          </label>
          <label className="m8-field">Unit of Measurement
            <input value={form.unit} onChange={e => setForm({ ...form, unit: e.target.value })} placeholder="Units / Cartons / Rolls" />
          </label>
          <label className="m8-field">Status
            <select value={form.status} onChange={e => setForm({ ...form, status: e.target.value })}>
              <option value="Active">Active</option>
              <option value="Inactive">Inactive</option>
            </select>
          </label>
          <label className="m8-field">Length (cm)
            <input type="number" step="0.01" min="0.01" value={form.length_cm} onChange={e => setForm({ ...form, length_cm: e.target.value })} />
          </label>
          <label className="m8-field">Width (cm)
            <input type="number" step="0.01" min="0.01" value={form.width_cm} onChange={e => setForm({ ...form, width_cm: e.target.value })} />
          </label>
          <label className="m8-field">Height (cm)
            <input type="number" step="0.01" min="0.01" value={form.height_cm} onChange={e => setForm({ ...form, height_cm: e.target.value })} />
          </label>
          <label className="m8-field">Weight (kg)
            <input type="number" step="0.01" min="0.01" value={form.weight_kg} onChange={e => setForm({ ...form, weight_kg: e.target.value })} />
          </label>
          <label className="m8-field full">Description
            <textarea rows={2} value={form.description} onChange={e => setForm({ ...form, description: e.target.value })} placeholder="Optional product handling specification" />
          </label>
          <div className="m8-actions" style={{ gridColumn: '1 / -1', justifyContent: 'flex-end', marginTop: 6 }}>
            <button type="button" className="m8-btn" onClick={onClose}>Cancel</button>
            <button type="submit" className="m8-btn primary" disabled={busy}>
              {busy ? 'Saving…' : initial ? 'Save Changes' : 'Create Product'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

export function StockAdjustmentModal({ item, onClose, onSave, busy, serverError }) {
  const [newQty, setNewQty] = useState(String(item.quantity_on_hand ?? 0))
  const [reserved, setReserved] = useState(String(item.reserved_quantity ?? 0))
  const [reorder, setReorder] = useState(String(item.reorder_level ?? 10))
  const [reason, setReason] = useState('')
  const [err, setErr] = useState('')

  function submit(e) {
    e.preventDefault()
    if (reason.trim().length < 3) {
      setErr('A detailed audit reason (minimum 3 characters) is required.')
      return
    }
    const q = Number.parseInt(newQty, 10)
    const r = Number.parseInt(reserved, 10)
    const rl = Number.parseInt(reorder, 10)
    if (Number.isNaN(q) || q < 0 || Number.isNaN(r) || r < 0 || r > q) {
      setErr('Reserved quantity cannot exceed new on-hand stock or be negative.')
      return
    }
    onSave({
      inventory_id: item.id,
      new_quantity: q,
      reserved_quantity: r,
      reorder_level: Number.isNaN(rl) ? 10 : Math.max(0, rl),
      reason: reason.trim(),
    })
  }

  return (
    <div className="m8-modal-backdrop" role="presentation">
      <div className="m8-modal" role="dialog" aria-modal="true" aria-label="Adjust Inventory Stock">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
          <h2 style={{ fontSize: 17, fontWeight: 800 }}>Adjust Stock · {item.name}</h2>
          <button type="button" className="m8-btn" aria-label="Close adjustment" onClick={onClose}><X size={16} /></button>
        </div>
        <p style={{ fontSize: 12, color: 'var(--muted)', marginBottom: 12 }}>
          Current on-hand: <strong>{item.quantity_on_hand}</strong> · Reserved: <strong>{item.reserved_quantity}</strong> · Facility: {item.warehouse_name}
        </p>
        {(err || serverError) && <p className="auth-error" role="alert">{err || serverError}</p>}
        <form onSubmit={submit} className="m8-form-grid">
          <label className="m8-field">New Quantity On Hand
            <input type="number" min="0" required value={newQty} onChange={e => setNewQty(e.target.value)} />
          </label>
          <label className="m8-field">Reserved Quantity
            <input type="number" min="0" required value={reserved} onChange={e => setReserved(e.target.value)} />
          </label>
          <label className="m8-field">Reorder Level
            <input type="number" min="0" required value={reorder} onChange={e => setReorder(e.target.value)} />
          </label>
          <label className="m8-field full">Adjustment Reason (Required for Audit Log)
            <input required minLength={3} value={reason} onChange={e => setReason(e.target.value)} placeholder="e.g. Cycle count physical reconciliation" />
          </label>
          <div className="m8-actions" style={{ gridColumn: '1 / -1', justifyContent: 'flex-end' }}>
            <button type="button" className="m8-btn" onClick={onClose}>Cancel</button>
            <button type="submit" className="m8-btn primary" disabled={busy}>{busy ? 'Applying…' : 'Confirm Adjustment'}</button>
          </div>
        </form>
      </div>
    </div>
  )
}

export function ConfirmActionModal({ title, description, confirmLabel, onConfirm, onClose, busy, danger, serverError }) {
  return (
    <div className="m8-modal-backdrop" role="presentation">
      <div className="m8-modal" style={{ width: 'min(420px, 100%)' }} role="dialog" aria-modal="true" aria-label={title}>
        <h2 style={{ fontSize: 17, fontWeight: 800, marginBottom: 8 }}>{title}</h2>
        <p style={{ fontSize: 13, color: '#456078', marginBottom: 16 }}>{description}</p>
        {serverError && <p className="auth-error" role="alert">{serverError}</p>}
        <div className="m8-actions" style={{ justifyContent: 'flex-end' }}>
          <button type="button" className="m8-btn" onClick={onClose}>Cancel</button>
          <button type="button" className={`m8-btn ${danger ? 'danger' : 'primary'}`} disabled={busy} onClick={onConfirm}>
            {busy ? 'Processing…' : confirmLabel}
          </button>
        </div>
      </div>
    </div>
  )
}

export function InventoryDetailDrawer({ item, product, onClose, onStockIn, onStockOut, onAdjust }) {
  if (!item) return null
  const cls = item.status === 'Healthy' ? 'green' : item.status === 'Low stock' ? 'amber' : 'red'
  return (
    <div className="m8-drawer-backdrop" role="presentation" onClick={onClose}>
      <aside className="m8-drawer" aria-label="Inventory Item Details" onClick={e => e.stopPropagation()}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <div>
            <span className={`m8-pill ${cls}`}>{item.status}</span>
            <h2 style={{ fontSize: 18, fontWeight: 800, marginTop: 6 }}>{item.name}</h2>
            <p style={{ fontSize: 12, color: 'var(--muted)' }}>SKU: {item.sku} · {item.warehouse_name}</p>
          </div>
          <button type="button" className="m8-btn" aria-label="Close drawer" onClick={onClose}><X size={16} /></button>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
          <div className="m8-kpi"><div className="m8-kpi-head">On Hand</div><strong>{number(item.quantity_on_hand)}</strong></div>
          <div className="m8-kpi"><div className="m8-kpi-head">Available</div><strong>{number(item.available_quantity)}</strong></div>
          <div className="m8-kpi"><div className="m8-kpi-head">Reserved</div><strong>{number(item.reserved_quantity)}</strong></div>
          <div className="m8-kpi"><div className="m8-kpi-head">Reorder Level</div><strong>{number(item.reorder_level)}</strong></div>
        </div>

        <div className="surface" style={{ padding: 14, fontSize: 13, display: 'grid', gap: 6 }}>
          <div><strong>Category:</strong> {item.category}</div>
          <div><strong>Unit Price (INR):</strong> {money(Math.round(item.unit_price_inr || 0))} / {item.unit}</div>
          <div><strong>Reorder Qty:</strong> {number(item.reorder_quantity)}</div>
          <div><strong>Min Stock Level:</strong> {number(item.min_stock_level)}</div>
          {product && (
            <>
              <div><strong>Dimensions:</strong> {product.length_cm} × {product.width_cm} × {product.height_cm} cm</div>
              <div><strong>Weight:</strong> {product.weight_kg} kg</div>
            </>
          )}
          <div><strong>Last Updated:</strong> {item.last_updated}</div>
        </div>

        <div className="m8-actions">
          <button type="button" className="m8-btn primary" onClick={() => onStockIn(item)}>Stock In</button>
          <button type="button" className="m8-btn" onClick={() => onStockOut(item)}>Stock Out</button>
          <button type="button" className="m8-btn cyan" onClick={() => onAdjust(item)}>Adjust Stock</button>
        </div>
      </aside>
    </div>
  )
}
