import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowRight, CheckCircle2, ClipboardList, IndianRupee,
  Package, Plus, RefreshCw, Search, Truck, XCircle,
} from 'lucide-react'
import {
  Bar, BarChart, CartesianGrid, Cell, Pie, PieChart,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { Badge } from '../../components/tables/Records'
import { apiErrorMessage, inventoryM8Api } from '../../services/inventoryM8'
import { money, number } from '../../utils/format'
import '../warehouse/inventory.css'

const PIE_COLORS = ['#10b981', '#0ea5e9', '#f59e0b', '#6366f1', '#ef4444']

export default function SupplierLiveView({ page = 'dashboard' }) {
  const [dashboard, setDashboard] = useState(null)
  const [catalog, setCatalog] = useState([])
  const [requests, setRequests] = useState([])
  const [transactions, setTransactions] = useState({ items: [], summary: {} })
  const [query, setQuery] = useState('')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [formOpen, setFormOpen] = useState(false)
  const [form, setForm] = useState({
    sku: '',
    product_name: '',
    category: 'Packaging',
    unit_price_inr: '250',
    available_quantity: '100',
    unit: 'Units',
    lead_time_days: '3',
  })

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      if (page === 'dashboard') {
        const res = await inventoryM8Api.supplierDashboard()
        setDashboard(res)
      } else if (page === 'catalog' || page === 'products') {
        const res = await inventoryM8Api.getMyCatalog()
        setCatalog(res.items || [])
      } else if (page === 'transactions') {
        const res = await inventoryM8Api.supplierTransactions()
        setTransactions({ items: res.items || [], summary: res.summary || {} })
      } else {
        const res = await inventoryM8Api.listPurchaseRequests()
        setRequests(res.items || [])
      }
    } catch (err) {
      setError(apiErrorMessage(err, 'Could not load live supplier records.'))
    } finally {
      setLoading(false)
    }
  }, [page])

  useEffect(() => {
    const timer = window.setTimeout(() => void load(), 0)
    return () => window.clearTimeout(timer)
  }, [load])

  const act = async (label, fn) => {
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await fn()
      setNotice(label)
      await load()
    } catch (err) {
      setError(apiErrorMessage(err, 'Supplier action failed.'))
    } finally {
      setBusy(false)
    }
  }

  const submitProduct = async e => {
    e.preventDefault()
    await act('Catalog product added.', () =>
      inventoryM8Api.addCatalogItem({
        sku: form.sku.trim(),
        product_name: form.product_name.trim(),
        category: form.category.trim(),
        unit_price_inr: Number(form.unit_price_inr),
        available_quantity: Number(form.available_quantity),
        unit: form.unit.trim() || 'Units',
        lead_time_days: Number(form.lead_time_days) || 3,
      }),
    )
    setFormOpen(false)
    setForm({
      sku: '',
      product_name: '',
      category: 'Packaging',
      unit_price_inr: '250',
      available_quantity: '100',
      unit: 'Units',
      lead_time_days: '3',
    })
  }

  const q = query.trim().toLowerCase()

  if (page === 'dashboard') {
    const k = dashboard?.kpis || {
      catalog_count: 0,
      pending_count: 0,
      in_transit_count: 0,
      delivered_value_inr: 0,
      total_requests: 0,
    }
    return (
      <div className="m8-shell">
        {error && <p className="auth-error" role="alert">{error}</p>}
        <div className="wh-stats">
          <Link to="/dashboard/supplier/catalog" className="surface wh-stat" style={{ textDecoration: 'none', color: 'inherit' }}>
            <div><span><Package size={19} /></span></div>
            <h2>Catalog Products</h2>
            <strong>{number(k.catalog_count)}</strong>
            <small>{number(k.active_catalog_count || 0)} active listings</small>
          </Link>
          <Link to="/dashboard/supplier/incoming" className="surface wh-stat" style={{ textDecoration: 'none', color: 'inherit' }}>
            <div><span><ClipboardList size={19} /></span></div>
            <h2>Pending Requests</h2>
            <strong>{number(k.pending_count)}</strong>
            <small>Awaiting accept / reject</small>
          </Link>
          <Link to="/dashboard/supplier/deliveries" className="surface wh-stat" style={{ textDecoration: 'none', color: 'inherit' }}>
            <div><span><Truck size={19} /></span></div>
            <h2>In Transit</h2>
            <strong>{number(k.in_transit_count)}</strong>
            <small>Dispatched shipments</small>
          </Link>
          <Link to="/dashboard/supplier/transactions" className="surface wh-stat" style={{ textDecoration: 'none', color: 'inherit' }}>
            <div><span><IndianRupee size={19} /></span></div>
            <h2>Delivered Value</h2>
            <strong>{money(Math.round(k.delivered_value_inr || 0))}</strong>
            <small>{number(k.delivered_count || 0)} completed order(s)</small>
          </Link>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))', gap: 16 }}>
          <section className="surface padded">
            <div className="surface-head" style={{ padding: 0, marginBottom: 12 }}>
              <div>
                <h2>Order Volume Trend</h2>
                <small>Monthly purchase order totals from MySQL</small>
              </div>
              <button type="button" className="m8-btn" onClick={() => void load()} disabled={loading}>
                <RefreshCw size={14} /> Refresh
              </button>
            </div>
            {(dashboard?.fulfilment_series || []).length ? (
              <div style={{ width: '100%', height: 240 }}>
                <ResponsiveContainer>
                  <BarChart data={dashboard.fulfilment_series}>
                    <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                    <XAxis dataKey="period" />
                    <YAxis />
                    <Tooltip formatter={v => money(Math.round(Number(v) || 0))} />
                    <Bar dataKey="value_inr" name="Order Value (INR)" fill="#10b981" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <p className="muted">{loading ? 'Loading order chart…' : 'No purchase orders recorded yet.'}</p>
            )}
          </section>

          <section className="surface padded">
            <div className="surface-head" style={{ padding: 0, marginBottom: 12 }}>
              <div>
                <h2>Status Breakdown</h2>
                <small>{number(k.total_requests || 0)} total assigned request(s)</small>
              </div>
            </div>
            {(dashboard?.status_breakdown || []).length ? (
              <div style={{ width: '100%', height: 240 }}>
                <ResponsiveContainer>
                  <PieChart>
                    <Pie data={dashboard.status_breakdown} dataKey="count" nameKey="status" innerRadius={50} outerRadius={84} paddingAngle={3}>
                      {dashboard.status_breakdown.map((entry, idx) => (
                        <Cell key={entry.status} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <p className="muted">{loading ? 'Loading status chart…' : 'No requests to chart yet.'}</p>
            )}
          </section>
        </div>

        <section className="surface records">
          <div className="surface-head">
            <div>
              <h2>Recent Requests</h2>
              <small>Live purchase requests from assigned warehouses</small>
            </div>
            <Link to="/dashboard/supplier/incoming" className="text-action">
              View all <ArrowRight size={14} />
            </Link>
          </div>
          {(dashboard?.recent_requests || []).length ? (
            <div className="scroll-table">
              <table>
                <thead>
                  <tr>
                    <th>Request ID</th>
                    <th>Warehouse</th>
                    <th>Units</th>
                    <th>Value (INR)</th>
                    <th>Expected Delivery</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {dashboard.recent_requests.map(r => (
                    <tr key={r.id}>
                      <td><strong>{r.request_number}</strong></td>
                      <td>{r.warehouse_name}</td>
                      <td>{number(r.total_units)}</td>
                      <td>{money(Math.round(r.total_estimated_cost || 0))}</td>
                      <td>{r.expected_delivery_date || '—'}</td>
                      <td><Badge value={r.status} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="empty"><ClipboardList /><p>{loading ? 'Loading requests…' : 'No incoming requests yet.'}</p></div>
          )}
        </section>
      </div>
    )
  }

  if (page === 'catalog' || page === 'products') {
    const filtered = catalog.filter(item =>
      !q || `${item.sku} ${item.product_name} ${item.category}`.toLowerCase().includes(q),
    )
    return (
      <div className="m8-shell">
        {error && <p className="auth-error" role="alert">{error}</p>}
        {notice && <p className="m8-notice" role="status">{notice}</p>}
        <section className="surface records">
          <div className="surface-head" style={{ flexWrap: 'wrap', gap: 10 }}>
            <div>
              <h2>{page === 'products' ? 'Product Management' : 'Product Catalog'} ({filtered.length})</h2>
              <small>MySQL-persisted supplier SKUs, pricing and stock availability</small>
            </div>
            <div className="filters" style={{ flexWrap: 'wrap', gap: 8 }}>
              <label>
                <Search size={15} />
                <input
                  type="search"
                  placeholder="Search SKU or product…"
                  value={query}
                  onChange={e => setQuery(e.target.value)}
                />
              </label>
              <button type="button" className="m8-btn" onClick={() => void load()} disabled={loading}>
                <RefreshCw size={14} /> Refresh
              </button>
              <button type="button" className="m8-btn m8-btn-primary" onClick={() => setFormOpen(v => !v)}>
                <Plus size={14} /> Add Product
              </button>
            </div>
          </div>

          {formOpen && (
            <form onSubmit={submitProduct} className="padded" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: 10, borderBottom: '1px solid var(--line, #253449)' }}>
              <input required placeholder="SKU" value={form.sku} onChange={e => setForm(f => ({ ...f, sku: e.target.value }))} />
              <input required placeholder="Product name" value={form.product_name} onChange={e => setForm(f => ({ ...f, product_name: e.target.value }))} />
              <input required placeholder="Category" value={form.category} onChange={e => setForm(f => ({ ...f, category: e.target.value }))} />
              <input required type="number" min="0" step="0.01" placeholder="Unit Price (INR)" value={form.unit_price_inr} onChange={e => setForm(f => ({ ...f, unit_price_inr: e.target.value }))} />
              <input required type="number" min="0" placeholder="Available Qty" value={form.available_quantity} onChange={e => setForm(f => ({ ...f, available_quantity: e.target.value }))} />
              <input required type="number" min="1" placeholder="Lead time (days)" value={form.lead_time_days} onChange={e => setForm(f => ({ ...f, lead_time_days: e.target.value }))} />
              <button type="submit" className="m8-btn m8-btn-primary" disabled={busy}>Save Product</button>
            </form>
          )}

          {filtered.length ? (
            <div className="scroll-table">
              <table>
                <thead>
                  <tr>
                    <th>SKU</th>
                    <th>Product</th>
                    <th>Category</th>
                    <th>Unit Price</th>
                    <th>Available Qty</th>
                    <th>Lead Time</th>
                    <th>Status</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map(item => (
                    <tr key={item.id}>
                      <td><strong>{item.sku}</strong></td>
                      <td>{item.product_name}</td>
                      <td>{item.category}</td>
                      <td>{money(Math.round(item.unit_price_inr || 0))}</td>
                      <td>{number(item.available_quantity)} {item.unit}</td>
                      <td>{item.lead_time_days} d</td>
                      <td><Badge value={item.is_available ? 'Available' : 'Unavailable'} /></td>
                      <td>
                        <button
                          type="button"
                          className="text-action"
                          disabled={busy}
                          onClick={() => void act(
                            `${item.product_name} marked ${item.is_available ? 'unavailable' : 'available'}.`,
                            () => inventoryM8Api.updateCatalogItem(item.id, { is_available: !item.is_available }),
                          )}
                        >
                          {item.is_available ? 'Pause' : 'Activate'}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="empty"><Package /><p>{loading ? 'Loading catalog…' : 'No catalog products found.'}</p></div>
          )}
        </section>
      </div>
    )
  }

  if (page === 'transactions') {
    const s = transactions.summary || {}
    const filtered = transactions.items.filter(t =>
      !q || `${t.reference} ${t.order_number} ${t.warehouse_name} ${t.payment_status}`.toLowerCase().includes(q),
    )
    return (
      <div className="m8-shell">
        {error && <p className="auth-error" role="alert">{error}</p>}
        <div className="wh-stats">
          <div className="surface wh-stat"><h2>Total Transactions</h2><strong>{number(s.total_transactions || 0)}</strong><small>All assigned purchase orders</small></div>
          <div className="surface wh-stat"><h2>Settled Value</h2><strong>{money(Math.round(s.settled_value_inr || 0))}</strong><small>Delivered &amp; confirmed orders</small></div>
          <div className="surface wh-stat"><h2>Pending Value</h2><strong>{money(Math.round(s.pending_value_inr || 0))}</strong><small>Active / in-transit orders</small></div>
        </div>
        <section className="surface records">
          <div className="surface-head" style={{ flexWrap: 'wrap', gap: 10 }}>
            <div><h2>Transaction History ({filtered.length})</h2><small>Derived live from MySQL purchase orders</small></div>
            <div className="filters" style={{ gap: 8 }}>
              <label><Search size={15} /><input type="search" placeholder="Search order or warehouse…" value={query} onChange={e => setQuery(e.target.value)} /></label>
              <button type="button" className="m8-btn" onClick={() => void load()} disabled={loading}><RefreshCw size={14} /> Refresh</button>
            </div>
          </div>
          {filtered.length ? (
            <div className="scroll-table">
              <table>
                <thead>
                  <tr><th>Reference</th><th>Order ID</th><th>Warehouse</th><th>Amount (INR)</th><th>Order Status</th><th>Payment</th><th>Date</th></tr>
                </thead>
                <tbody>
                  {filtered.map(t => (
                    <tr key={t.id}>
                      <td><strong>{t.reference}</strong></td>
                      <td>{t.order_number}</td>
                      <td>{t.warehouse_name}</td>
                      <td>{money(Math.round(t.amount_inr || 0))}</td>
                      <td><Badge value={t.order_status} /></td>
                      <td><Badge value={t.payment_status} /></td>
                      <td>{t.transaction_date || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="empty"><IndianRupee /><p>{loading ? 'Loading transactions…' : 'No transaction records found.'}</p></div>
          )}
        </section>
      </div>
    )
  }

  // incoming, orders, deliveries
  const scoped = requests.filter(r => {
    const low = String(r.status || '').toLowerCase()
    if (page === 'incoming' && !['pending', 'accepted'].includes(low)) return false
    if (page === 'deliveries' && !['dispatched', 'in transit', 'received', 'delivered', 'completed'].includes(low)) return false
    return !q || `${r.request_number} ${r.warehouse_name} ${r.status}`.toLowerCase().includes(q)
  })

  return (
    <div className="m8-shell">
      {error && <p className="auth-error" role="alert">{error}</p>}
      {notice && <p className="m8-notice" role="status">{notice}</p>}
      <section className="surface records">
        <div className="surface-head" style={{ flexWrap: 'wrap', gap: 10 }}>
          <div>
            <h2>
              {page === 'incoming' ? 'Incoming Requests' : page === 'deliveries' ? 'Delivery Tracking' : 'Order Management'} ({scoped.length})
            </h2>
            <small>Live purchase requests stored in MySQL</small>
          </div>
          <div className="filters" style={{ gap: 8 }}>
            <label><Search size={15} /><input type="search" placeholder="Search request or warehouse…" value={query} onChange={e => setQuery(e.target.value)} /></label>
            <button type="button" className="m8-btn" onClick={() => void load()} disabled={loading}><RefreshCw size={14} /> Refresh</button>
          </div>
        </div>
        {scoped.length ? (
          <div className="scroll-table">
            <table>
              <thead>
                <tr>
                  <th>Request ID</th>
                  <th>Warehouse</th>
                  <th>Items</th>
                  <th>Value (INR)</th>
                  <th>Expected Delivery</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {scoped.map(r => (
                  <tr key={r.id}>
                    <td><strong>{r.request_number}</strong></td>
                    <td>{r.warehouse_name}</td>
                    <td>{(r.items || []).map(i => `${i.product_name} (${i.requested_quantity})`).join(', ') || '—'}</td>
                    <td>{money(Math.round(r.total_estimated_cost || 0))}</td>
                    <td>{r.expected_delivery_date || '—'}</td>
                    <td><Badge value={r.status} /></td>
                    <td>
                      <div className="inline-actions" style={{ gap: 6 }}>
                        {r.status === 'Pending' && (
                          <>
                            <button
                              type="button"
                              className="m8-btn m8-btn-primary"
                              disabled={busy}
                              onClick={() => void act(`Accepted ${r.request_number}.`, () => inventoryM8Api.acceptRequest(r.id))}
                            >
                              <CheckCircle2 size={13} /> Accept
                            </button>
                            <button
                              type="button"
                              className="m8-btn"
                              disabled={busy}
                              onClick={() => void act(`Rejected ${r.request_number}.`, () => inventoryM8Api.rejectRequest(r.id, 'Declined by supplier'))}
                            >
                              <XCircle size={13} /> Reject
                            </button>
                          </>
                        )}
                        {['Accepted', 'Processing', 'Partially Received'].includes(r.status) && (
                          <button
                            type="button"
                            className="m8-btn m8-btn-primary"
                            disabled={busy}
                            onClick={() => void act(`Dispatched ${r.request_number}.`, () => inventoryM8Api.dispatchRequest(r.id, {}))}
                          >
                            <Truck size={13} /> Dispatch
                          </button>
                        )}
                        {['Dispatched', 'Received', 'Rejected'].includes(r.status) && (
                          <span className="muted" style={{ fontSize: 12 }}>
                            {r.deliveries?.[0]?.dispatch_reference || r.status}
                          </span>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="empty"><Truck /><p>{loading ? 'Loading records…' : 'No matching purchase requests.'}</p></div>
        )}
      </section>
    </div>
  )
}
