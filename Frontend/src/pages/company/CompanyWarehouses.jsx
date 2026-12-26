import { useCallback, useEffect, useState } from 'react'
import { Building2, Eye, Gauge, RefreshCw, Search, Warehouse } from 'lucide-react'
import Dialog from '../../components/common/Dialog'
import WarehouseMap from '../../components/map/WarehouseMap'
import { Badge } from '../../components/tables/Records'
import { companyApi } from '../../services/company'
import { money, number, units } from '../../utils/format'
import '../warehouse/inventory.css'

export default function CompanyWarehouses() {
  const [payload, setPayload] = useState({
    items: [],
    summary: { total_warehouses: 0, active_warehouses: 0, total_capacity: 0, total_occupied: 0, avg_utilization_pct: 0 },
    cities: [],
  })
  const [query, setQuery] = useState('')
  const [city, setCity] = useState('')
  const [status, setStatus] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [selected, setSelected] = useState(null)

  const load = useCallback(async (signal) => {
    setLoading(true)
    setError('')
    try {
      const params = {}
      if (query.trim()) params.q = query.trim()
      if (city) params.city = city
      if (status) params.status = status
      const res = await companyApi.warehouses(params, signal)
      if (!signal?.aborted) setPayload(res.data)
    } catch (err) {
      if (!signal?.aborted) setError(err.response?.data?.detail || 'Could not load assigned warehouses.')
    } finally {
      if (!signal?.aborted) setLoading(false)
    }
  }, [query, city, status])

  useEffect(() => {
    const controller = new AbortController()
    const timer = window.setTimeout(() => void load(controller.signal), 120)
    return () => {
      window.clearTimeout(timer)
      controller.abort()
    }
  }, [load])

  const { items, summary, cities } = payload

  return (
    <div className="m8-shell">
      <div className="wh-stats">
        <div className="surface wh-stat">
          <div><span><Warehouse size={19} /></span></div>
          <h2>Total Warehouses</h2>
          <strong>{number(summary.total_warehouses)}</strong>
          <small>Assigned to your company</small>
        </div>
        <div className="surface wh-stat">
          <div><span><Building2 size={19} /></span></div>
          <h2>Active Warehouses</h2>
          <strong>{number(summary.active_warehouses)}</strong>
          <small>Operational &amp; ready</small>
        </div>
        <div className="surface wh-stat">
          <div><span><Warehouse size={19} /></span></div>
          <h2>Total Storage Capacity</h2>
          <strong>{units(Math.round(summary.total_capacity))}</strong>
          <small>{units(Math.round(summary.total_occupied))} occupied</small>
        </div>
        <div className="surface wh-stat">
          <div><span><Gauge size={19} /></span></div>
          <h2>Average Utilization</h2>
          <strong>{summary.avg_utilization_pct}%</strong>
          <small>Across assigned facilities</small>
        </div>
      </div>

      {error && <p className="auth-error" role="alert">{error}</p>}

      <section className="surface records" aria-label="Company warehouse management table">
        <div className="surface-head" style={{ flexWrap: 'wrap', gap: 10 }}>
          <div>
            <h2>Assigned Warehouse Management ({items.length})</h2>
            <small>Read-only operational overview of facilities assigned to your organization</small>
          </div>
          <div className="filters" style={{ flexWrap: 'wrap', gap: 8 }}>
            <label>
              <Search size={15} />
              <input
                type="search"
                aria-label="Search warehouses"
                placeholder="Search name, city or provider…"
                value={query}
                onChange={e => setQuery(e.target.value)}
              />
            </label>
            {cities.length > 0 && (
              <select aria-label="Filter warehouses by location" value={city} onChange={e => setCity(e.target.value)}>
                <option value="">All locations</option>
                {cities.map(c => <option key={c} value={c}>{c}</option>)}
              </select>
            )}
            <select aria-label="Filter warehouses by status" value={status} onChange={e => setStatus(e.target.value)}>
              <option value="">All statuses</option>
              <option value="Available">Available</option>
              <option value="Near capacity">Near capacity</option>
              <option value="Full">Full</option>
            </select>
            <button type="button" className="m8-btn" onClick={() => void load()} disabled={loading}>
              <RefreshCw size={14} /> Refresh
            </button>
          </div>
        </div>

        {loading && !items.length ? (
          <p className="padded" role="status">Loading assigned warehouses…</p>
        ) : items.length ? (
          <div className="scroll-table">
            <table>
              <thead>
                <tr>
                  <th>Warehouse</th>
                  <th>Location</th>
                  <th>Capacity</th>
                  <th>Occupied / Free</th>
                  <th>Utilization</th>
                  <th>Inventory</th>
                  <th>Status</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {items.map(w => (
                  <tr key={w.id}>
                    <td>
                      <strong>{w.name}</strong>
                      <div className="muted" style={{ fontSize: 12 }}>{w.provider_name} · {w.warehouse_type}</div>
                    </td>
                    <td>{w.city}{w.state ? `, ${w.state}` : ''}</td>
                    <td>{units(w.capacity)}</td>
                    <td>{units(w.used)} / {units(w.available_area)}</td>
                    <td><strong>{w.utilization_pct}%</strong></td>
                    <td>{number(w.inventory_count)} items ({number(w.available_stock)} avail)</td>
                    <td><Badge value={w.status} /></td>
                    <td>
                      <button type="button" className="text-action" onClick={() => setSelected(w)}>
                        <Eye size={13} /> Details
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="empty">
            <Warehouse />
            <p>No assigned warehouses found. Accept a warehouse proposal in My Warehouses to monitor assigned locations here.</p>
          </div>
        )}
      </section>

      {selected && (
        <Dialog title={`Warehouse · ${selected.name}`} close={() => setSelected(null)}>
          <Badge value={selected.status} />
          <dl className="co-details" style={{ marginTop: 12 }}>
            <dt>Provider</dt><dd>{selected.provider_name}</dd>
            <dt>Location</dt><dd>{selected.address}</dd>
            <dt>Capacity</dt><dd>{units(selected.capacity)}</dd>
            <dt>Reserved for You</dt><dd>{units(selected.reserved_for_company_m2)}</dd>
            <dt>Available Space</dt><dd>{units(selected.available_area)}</dd>
            <dt>Utilization</dt><dd>{selected.utilization_pct}%</dd>
            {selected.monthly_rental_cost_inr != null && (
              <><dt>Monthly Rental</dt><dd>{money(Math.round(selected.monthly_rental_cost_inr))}</dd></>
            )}
          </dl>

          {selected.latitude != null && selected.longitude != null && (
            <div style={{ marginTop: 12 }}>
              <WarehouseMap
                ariaLabel={`${selected.name} location map`}
                height={220}
                showLegend={false}
                userRole="company"
                markers={[{
                  id: `wh-${selected.id}`,
                  lat: selected.latitude,
                  lon: selected.longitude,
                  category: 'warehouse',
                  title: selected.name,
                  info: {
                    warehouse_id: selected.id,
                    warehouse_name: selected.name,
                    address: selected.address,
                    capacity: selected.capacity,
                    available_area: selected.available_area,
                    status: selected.status,
                  },
                  allowRoute: false,
                }]}
              />
            </div>
          )}

          <h3 style={{ fontSize: 14, fontWeight: 700, marginTop: 14 }}>Warehouse Inventory ({selected.inventory.length})</h3>
          {selected.inventory.length ? (
            <div className="scroll-table" style={{ marginTop: 6 }}>
              <table>
                <thead><tr><th>SKU</th><th>Product</th><th>Available</th><th>Status</th></tr></thead>
                <tbody>
                  {selected.inventory.map(it => (
                    <tr key={it.id}>
                      <td>{it.sku}</td>
                      <td>{it.name}</td>
                      <td>{number(it.available_quantity)}</td>
                      <td><Badge value={it.status} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : <p className="muted" style={{ marginTop: 4 }}>No inventory stored in this warehouse yet.</p>}

          <h3 style={{ fontSize: 14, fontWeight: 700, marginTop: 14 }}>Related Orders ({selected.orders.length})</h3>
          {selected.orders.length ? (
            <div className="scroll-table" style={{ marginTop: 6 }}>
              <table>
                <thead><tr><th>Order ID</th><th>Supplier</th><th>Qty</th><th>Status</th></tr></thead>
                <tbody>
                  {selected.orders.map(o => (
                    <tr key={o.order_ref}>
                      <td><strong>{o.order_id}</strong></td>
                      <td>{o.supplier_name}</td>
                      <td>{number(o.quantity)}</td>
                      <td><Badge value={o.status} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : <p className="muted" style={{ marginTop: 4 }}>No orders recorded for this warehouse yet.</p>}
        </Dialog>
      )}
    </div>
  )
}
