import { useCallback, useEffect, useState } from 'react'
import { CheckCircle2, Clock, Eye, Receipt, RefreshCw, Search, XCircle } from 'lucide-react'
import Dialog from '../../components/common/Dialog'
import { Badge } from '../../components/tables/Records'
import { companyApi } from '../../services/company'
import { money, number } from '../../utils/format'
import '../warehouse/inventory.css'

export default function CompanyOrders() {
  const [payload, setPayload] = useState({
    items: [],
    summary: { total_orders: 0, pending_orders: 0, completed_orders: 0, cancelled_orders: 0 },
    warehouses: [],
  })
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState('')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const [warehouseId, setWarehouseId] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [receivingId, setReceivingId] = useState(null)
  const [selected, setSelected] = useState(null)

  const canReceive = o =>
    o?.source === 'Purchase Request' &&
    String(o?.order_ref || '').startsWith('PR-') &&
    o.status === 'Dispatched' &&
    o.deliveries?.some(delivery => delivery.status === 'Dispatched')

  const confirmReceipt = async order => {
    const id = Number(String(order.order_ref).replace('PR-', ''))
    if (!id) return
    setReceivingId(id)
    setError('')
    setNotice('')
    try {
      const res = await companyApi.receiveOrder(id)
      const count = res.data?.updated_inventory?.length || 0
      setNotice(`Receipt confirmed for ${res.data?.order_id || order.order_id}. Updated ${count} inventory record(s).`)
      setSelected(null)
      await load()
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not confirm order receipt.')
    } finally {
      setReceivingId(null)
    }
  }

  const load = useCallback(async (signal) => {
    setLoading(true)
    setError('')
    try {
      const params = {}
      if (query.trim()) params.q = query.trim()
      if (status) params.status = status
      if (dateFrom) params.date_from = dateFrom
      if (dateTo) params.date_to = dateTo
      if (warehouseId) params.warehouse_id = Number(warehouseId)
      const res = await companyApi.orders(params, signal)
      if (!signal?.aborted) setPayload(res.data)
    } catch (err) {
      if (!signal?.aborted) {
        setError(err.response?.data?.detail || 'Could not load company order history.')
      }
    } finally {
      if (!signal?.aborted) setLoading(false)
    }
  }, [query, status, dateFrom, dateTo, warehouseId])

  useEffect(() => {
    const controller = new AbortController()
    const timer = window.setTimeout(() => void load(controller.signal), 120)
    return () => {
      window.clearTimeout(timer)
      controller.abort()
    }
  }, [load])

  const { items, summary, warehouses } = payload

  return (
    <div className="m8-shell">
      <div className="wh-stats">
        <div className="surface wh-stat">
          <div><span><Receipt size={19} /></span></div>
          <h2>Total Orders</h2>
          <strong>{number(summary.total_orders)}</strong>
          <small>Orders across assigned warehouses</small>
        </div>
        <div className="surface wh-stat">
          <div><span><Clock size={19} /></span></div>
          <h2>Pending Orders</h2>
          <strong>{number(summary.pending_orders)}</strong>
          <small>Pending, accepted or in transit</small>
        </div>
        <div className="surface wh-stat">
          <div><span><CheckCircle2 size={19} /></span></div>
          <h2>Completed Orders</h2>
          <strong>{number(summary.completed_orders)}</strong>
          <small>Received or delivered</small>
        </div>
        <div className="surface wh-stat">
          <div><span><XCircle size={19} /></span></div>
          <h2>Cancelled Orders</h2>
          <strong>{number(summary.cancelled_orders)}</strong>
          <small>Rejected or cancelled</small>
        </div>
      </div>

      {error && <p className="auth-error" role="alert">{error}</p>}
      {notice && <p className="m8-notice" role="status">{notice}</p>}

      <section className="surface records" aria-label="Company order history table">
        <div className="surface-head" style={{ flexWrap: 'wrap', gap: 10 }}>
          <div>
            <h2>Order History ({items.length})</h2>
            <small>Previous and ongoing purchase requests &amp; orders tied to your assigned warehouses</small>
          </div>
          <div className="filters" style={{ flexWrap: 'wrap', gap: 8 }}>
            <label>
              <Search size={15} />
              <input
                type="search"
                aria-label="Search orders"
                placeholder="Order ID, product or supplier…"
                value={query}
                onChange={e => setQuery(e.target.value)}
              />
            </label>
            <select aria-label="Filter by order status" value={status} onChange={e => setStatus(e.target.value)}>
              <option value="">All statuses</option>
              <option value="pending">Pending / Active</option>
              <option value="completed">Completed</option>
              <option value="cancelled">Cancelled / Rejected</option>
              <option value="Processing">Processing</option>
              <option value="Dispatched">Dispatched</option>
              <option value="Received">Received</option>
            </select>
            <input type="date" aria-label="From date" value={dateFrom} onChange={e => setDateFrom(e.target.value)} />
            <input type="date" aria-label="To date" value={dateTo} onChange={e => setDateTo(e.target.value)} />
            {warehouses.length > 0 && (
              <select aria-label="Filter by warehouse" value={warehouseId} onChange={e => setWarehouseId(e.target.value)}>
                <option value="">All warehouses</option>
                {warehouses.map(w => <option key={w.id} value={w.id}>{w.name}</option>)}
              </select>
            )}
            <button type="button" className="m8-btn" onClick={() => void load()} disabled={loading}>
              <RefreshCw size={14} /> Refresh
            </button>
          </div>
        </div>

        {loading && !items.length ? (
          <p className="padded" role="status">Loading order history…</p>
        ) : items.length ? (
          <div className="scroll-table">
            <table>
              <thead>
                <tr>
                  <th>Order ID</th>
                  <th>Product</th>
                  <th>Supplier</th>
                  <th>Qty</th>
                  <th>Value (INR)</th>
                  <th>Order Date</th>
                  <th>Expected Delivery</th>
                  <th>Status</th>
                  <th>Payment</th>
                  <th>Details</th>
                </tr>
              </thead>
              <tbody>
                {items.map(o => (
                  <tr key={o.order_ref}>
                    <td><strong>{o.order_id}</strong><div className="muted" style={{ fontSize: 11 }}>{o.source}</div></td>
                    <td>{o.product_name}<div className="muted" style={{ fontSize: 12 }}>{o.warehouse_name}</div></td>
                    <td>{o.supplier_name}</td>
                    <td>{number(o.quantity)}</td>
                    <td>{money(Math.round(o.total_value_inr || 0))}</td>
                    <td>{o.order_date || '—'}</td>
                    <td>{o.expected_delivery_date || '—'}</td>
                    <td><Badge value={o.status} /></td>
                    <td><span className="muted" style={{ fontSize: 12 }}>{o.payment_status}</span></td>
                    <td>
                      <div className="inline-actions" style={{ gap: 6 }}>
                        <button type="button" className="text-action" onClick={() => setSelected(o)}>
                          <Eye size={13} /> View
                        </button>
                        {canReceive(o) && (
                          <button
                            type="button"
                            className="m8-btn m8-btn-primary"
                            style={{ padding: '4px 10px', fontSize: 12 }}
                            disabled={receivingId !== null}
                            onClick={() => void confirmReceipt(o)}
                          >
                            Confirm Receipt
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
          <div className="empty">
            <Receipt />
            <p>No orders match your current filters.</p>
          </div>
        )}
      </section>

      {selected && (
        <Dialog title={`Order Details · ${selected.order_id}`} close={() => setSelected(null)}>
          <Badge value={selected.status} />
          <dl className="co-details" style={{ marginTop: 12 }}>
            <dt>Source</dt><dd>{selected.source}</dd>
            <dt>Warehouse</dt><dd>{selected.warehouse_name}</dd>
            <dt>Supplier</dt><dd>{selected.supplier_name}</dd>
            <dt>Order Date</dt><dd>{selected.order_date_display || selected.order_date || '—'}</dd>
            <dt>Expected Delivery</dt><dd>{selected.expected_delivery_date || 'Not specified'}</dd>
            <dt>Total Value</dt><dd>{money(Math.round(selected.total_value_inr || 0))}</dd>
            <dt>Payment Status</dt><dd>{selected.payment_status}</dd>
            {selected.remarks && <><dt>Remarks</dt><dd>{selected.remarks}</dd></>}
          </dl>
          <h3 style={{ fontSize: 14, fontWeight: 700, marginTop: 14 }}>Line Items</h3>
          <div className="scroll-table" style={{ marginTop: 6 }}>
            <table>
              <thead>
                <tr><th>Product</th><th>SKU</th><th>Requested</th><th>Received</th><th>Unit Price</th></tr>
              </thead>
              <tbody>
                {(selected.items || []).map((it, idx) => (
                  <tr key={idx}>
                    <td>{it.product_name}</td>
                    <td>{it.sku || '—'}</td>
                    <td>{number(it.requested_quantity)}</td>
                    <td>{number(it.received_quantity)}</td>
                    <td>{money(Math.round(it.unit_price_inr || 0))}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {canReceive(selected) && (
            <div className="inline-actions" style={{ marginTop: 14, justifyContent: 'flex-end' }}>
              <button
                type="button"
                className="m8-btn m8-btn-primary"
                disabled={receivingId !== null}
                onClick={() => void confirmReceipt(selected)}
              >
                <CheckCircle2 size={14} /> Confirm Receipt &amp; Update Inventory
              </button>
            </div>
          )}
        </Dialog>
      )}
    </div>
  )
}
