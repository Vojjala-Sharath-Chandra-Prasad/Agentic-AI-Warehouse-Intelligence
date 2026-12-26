import { useCallback, useEffect, useState } from 'react'
import { Boxes, ChartColumn, Receipt, RefreshCw, Users, Warehouse } from 'lucide-react'
import {
  Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart,
  Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { companyApi } from '../../services/company'
import { number, units } from '../../utils/format'
import '../warehouse/inventory.css'

const PIE_COLORS = ['#059669', '#d97706', '#dc2626']

export default function CompanyAnalytics() {
  const [data, setData] = useState(null)
  const [warehouseId, setWarehouseId] = useState('')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const load = useCallback(async (signal) => {
    setLoading(true)
    setError('')
    try {
      const params = {}
      if (warehouseId) params.warehouse_id = Number(warehouseId)
      if (dateFrom) params.date_from = dateFrom
      if (dateTo) params.date_to = dateTo
      const res = await companyApi.analytics(params, signal)
      if (!signal?.aborted) setData(res.data)
    } catch (err) {
      if (!signal?.aborted) {
        setError(err.response?.data?.detail || 'Could not load company analytics.')
      }
    } finally {
      if (!signal?.aborted) setLoading(false)
    }
  }, [warehouseId, dateFrom, dateTo])

  useEffect(() => {
    const controller = new AbortController()
    const timer = window.setTimeout(() => void load(controller.signal), 0)
    return () => {
      window.clearTimeout(timer)
      controller.abort()
    }
  }, [load])

  const tooltipStyle = {
    backgroundColor: 'var(--tooltip-bg)',
    borderColor: 'var(--tooltip-border)',
    color: 'var(--ink)',
    borderRadius: '10px',
  }

  return (
    <div className="m8-shell">
      <section className="surface padded" aria-label="Analytics filters">
        <div className="surface-head" style={{ padding: 0, flexWrap: 'wrap', gap: 10 }}>
          <div>
            <h2>Operational Analytics (Live MySQL Data)</h2>
            <small>Every chart and metric is computed directly from your authorized warehouse, inventory, order, and supplier records.</small>
          </div>
          <div className="filters" style={{ flexWrap: 'wrap', gap: 8 }}>
            <select aria-label="Filter analytics by warehouse" value={warehouseId} onChange={e => setWarehouseId(e.target.value)}>
              <option value="">All assigned warehouses</option>
              {(data?.filters?.warehouses || []).map(w => (
                <option key={w.id} value={w.id}>{w.name}</option>
              ))}
            </select>
            <input type="date" aria-label="Analytics start date" value={dateFrom} onChange={e => setDateFrom(e.target.value)} />
            <input type="date" aria-label="Analytics end date" value={dateTo} onChange={e => setDateTo(e.target.value)} />
            <button type="button" className="m8-btn" onClick={() => void load()} disabled={loading}>
              <RefreshCw size={14} /> Refresh
            </button>
          </div>
        </div>
      </section>

      {error && <p className="auth-error" role="alert">{error}</p>}
      {loading && !data && <p role="status">Computing live analytics…</p>}

      {data && (
        <>
          <div className="wh-stats">
            <div className="surface wh-stat">
              <div><span><Boxes size={19} /></span></div>
              <h2>Inventory / Available</h2>
              <strong>{number(data.inventory.available_stock)}</strong>
              <small>{number(data.inventory.total_quantity)} on hand · {number(data.inventory.low_stock_count)} low stock</small>
            </div>
            <div className="surface wh-stat">
              <div><span><Receipt size={19} /></span></div>
              <h2>Orders</h2>
              <strong>{number(data.orders.total_orders)}</strong>
              <small>{number(data.orders.completed_orders)} completed · {number(data.orders.pending_orders)} pending</small>
            </div>
            <div className="surface wh-stat">
              <div><span><Warehouse size={19} /></span></div>
              <h2>Warehouses &amp; Utilization</h2>
              <strong>{data.warehouses.avg_utilization_pct}%</strong>
              <small>{number(data.warehouses.total_assigned)} assigned · {units(data.warehouses.total_capacity)}</small>
            </div>
            <div className="surface wh-stat">
              <div><span><Users size={19} /></span></div>
              <h2>Active Suppliers</h2>
              <strong>{number(data.suppliers.active_suppliers)}</strong>
              <small>{number(data.suppliers.total_suppliers)} total · {number(data.suppliers.inactive_suppliers)} inactive</small>
            </div>
          </div>

          <div className="wh-grid">
            <section className="surface wh-chart" aria-label="Inventory distribution by category">
              <div className="surface-head">
                <div>
                  <h2>Inventory by Category</h2>
                  <small>Total quantity &amp; available stock per category</small>
                </div>
              </div>
              {data.inventory.category_distribution.length ? (
                <ResponsiveContainer width="100%" height={260}>
                  <BarChart data={data.inventory.category_distribution} margin={{ top: 10, right: 16, left: 0, bottom: 8 }}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--chart-grid)" />
                    <XAxis dataKey="category" stroke="var(--chart-tick)" tickLine={false} axisLine={false} />
                    <YAxis stroke="var(--chart-tick)" tickLine={false} axisLine={false} />
                    <Tooltip contentStyle={tooltipStyle} />
                    <Legend />
                    <Bar dataKey="quantity" name="On Hand" fill="#059669" radius={[4, 4, 0, 0]} isAnimationActive={false} />
                    <Bar dataKey="available" name="Available" fill="#0891b2" radius={[4, 4, 0, 0]} isAnimationActive={false} />
                  </BarChart>
                </ResponsiveContainer>
              ) : (
                <div className="wh-no-records" style={{ minHeight: 220 }}><ChartColumn size={22} /><p>No inventory data available yet.</p></div>
              )}
            </section>

            <section className="surface wh-chart" aria-label="Order status breakdown">
              <div className="surface-head">
                <div>
                  <h2>Order Status Breakdown</h2>
                  <small>Completed, pending/active, and cancelled/rejected</small>
                </div>
              </div>
              {data.orders.total_orders > 0 ? (
                <ResponsiveContainer width="100%" height={260}>
                  <PieChart>
                    <Pie
                      data={data.orders.status_breakdown}
                      dataKey="value"
                      nameKey="name"
                      cx="50%"
                      cy="50%"
                      innerRadius={58}
                      outerRadius={92}
                      paddingAngle={2}
                      isAnimationActive={false}
                    >
                      {data.orders.status_breakdown.map((entry, idx) => (
                        <Cell key={entry.name} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip contentStyle={tooltipStyle} />
                    <Legend />
                  </PieChart>
                </ResponsiveContainer>
              ) : (
                <div className="wh-no-records" style={{ minHeight: 220 }}><Receipt size={22} /><p>No orders recorded in this date range.</p></div>
              )}
            </section>
          </div>

          <div className="wh-grid">
            <section className="surface wh-chart" aria-label="Order trends over time">
              <div className="surface-head">
                <div>
                  <h2>Order Trends Over Time</h2>
                  <small>Daily order count and requested units</small>
                </div>
              </div>
              {data.orders.trends.length ? (
                <ResponsiveContainer width="100%" height={260}>
                  <LineChart data={data.orders.trends} margin={{ top: 10, right: 16, left: 0, bottom: 8 }}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--chart-grid)" />
                    <XAxis dataKey="date" stroke="var(--chart-tick)" tickLine={false} axisLine={false} />
                    <YAxis stroke="var(--chart-tick)" tickLine={false} axisLine={false} />
                    <Tooltip contentStyle={tooltipStyle} />
                    <Legend />
                    <Line type="monotone" dataKey="orders" name="Orders" stroke="#059669" strokeWidth={2.5} isAnimationActive={false} />
                    <Line type="monotone" dataKey="quantity" name="Units" stroke="#2563eb" strokeWidth={2} isAnimationActive={false} />
                  </LineChart>
                </ResponsiveContainer>
              ) : (
                <div className="wh-no-records" style={{ minHeight: 220 }}><ChartColumn size={22} /><p>No dated orders available yet.</p></div>
              )}
            </section>

            <section className="surface wh-chart" aria-label="Warehouse-wise inventory distribution">
              <div className="surface-head">
                <div>
                  <h2>Warehouse-wise Inventory</h2>
                  <small>Units stored across your assigned warehouses</small>
                </div>
              </div>
              {data.inventory.warehouse_distribution.length ? (
                <ResponsiveContainer width="100%" height={260}>
                  <BarChart data={data.inventory.warehouse_distribution} margin={{ top: 10, right: 16, left: 0, bottom: 8 }}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--chart-grid)" />
                    <XAxis dataKey="warehouse_name" stroke="var(--chart-tick)" tickLine={false} axisLine={false} />
                    <YAxis stroke="var(--chart-tick)" tickLine={false} axisLine={false} />
                    <Tooltip contentStyle={tooltipStyle} />
                    <Legend />
                    <Bar dataKey="quantity" name="On Hand" fill="#7c3aed" radius={[4, 4, 0, 0]} isAnimationActive={false} />
                    <Bar dataKey="available" name="Available" fill="#10b981" radius={[4, 4, 0, 0]} isAnimationActive={false} />
                  </BarChart>
                </ResponsiveContainer>
              ) : (
                <div className="wh-no-records" style={{ minHeight: 220 }}><Warehouse size={22} /><p>No warehouse inventory assigned yet.</p></div>
              )}
            </section>
          </div>

          <section className="surface records" aria-label="Supplier performance analytics">
            <div className="surface-head">
              <div>
                <h2>Supplier Performance &amp; Order Distribution</h2>
                <small>Calculated strictly from completed vs total orders linked to your assigned warehouses</small>
              </div>
            </div>
            {data.suppliers.order_distribution.length ? (
              <div className="scroll-table">
                <table>
                  <thead>
                    <tr>
                      <th>Supplier</th>
                      <th>Total Orders</th>
                      <th>Completed Orders</th>
                      <th>Total Units</th>
                      <th>Completion Rate</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.suppliers.order_distribution.map(s => (
                      <tr key={s.supplier_name}>
                        <td><strong>{s.supplier_name}</strong></td>
                        <td>{number(s.order_count)}</td>
                        <td>{number(s.completed_count)}</td>
                        <td>{number(s.total_quantity)}</td>
                        <td><strong>{s.completion_rate_pct}%</strong></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="empty"><Users /><p>No supplier orders linked to your assigned warehouses yet.</p></div>
            )}
          </section>
        </>
      )}
    </div>
  )
}
