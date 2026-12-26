import {
  AlertTriangle, Bot, RefreshCw, Sparkles, TrendingUp,
} from 'lucide-react'
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell,
  Legend, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { money, number } from '../../utils/format'

const PIE_COLORS = ['#16a34a', '#d97706', '#dc2626', '#0891b2']

export default function InventoryAnalyticsPanel({
  analytics,
  agentReport,
  analyzing,
  onAnalyze,
}) {
  const movementSeries = analytics?.movement || []
  const stockDistribution = (analytics?.status_distribution || []).map(item => ({
    name: item.status,
    value: item.count,
  }))
  const categoryDistribution = analytics?.category_distribution || []
  const trendSeries = movementSeries.map(d => ({
    date: d.date.slice(5),
    net_change: d.inbound - d.outbound,
    volume: d.inbound + d.outbound,
  }))
  const lowStockCounts = (analytics?.alerts || []).reduce((acc, a) => {
    const key = String(a.created_at || '').slice(0, 10) || 'Recent'
    acc[key] = (acc[key] || 0) + 1
    return acc
  }, {})
  const lowStockTrend = Object.entries(lowStockCounts).map(([date, count]) => ({ date, count }))

  const demandFrequent = agentReport?.demand?.frequent_products || []
  const topStocked = analytics?.top_stocked_items || []
  const metrics = agentReport?.metrics || {}
  const turnover =
    metrics.total_on_hand > 0 && agentReport?.demand?.predicted_30d > 0
      ? Number((agentReport.demand.predicted_30d / metrics.total_on_hand).toFixed(2))
      : null

  const explanation = agentReport?.explanation || {}
  const recommendations = agentReport?.recommendations || []
  const problems = agentReport?.problems || []

  return (
    <div className="m8-shell">
      <section className="m8-ai-card" aria-label="AI Inventory Intelligence Panel">
        <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <Sparkles size={20} color="#b7fa69" />
            <div>
              <h2 style={{ fontSize: 16, fontWeight: 800 }}>AI Inventory Intelligence Agent</h2>
              <p style={{ fontSize: 12, color: '#a8cad8', margin: 0 }}>
                LangGraph workflow · Deterministic stock math + demand velocity + {explanation.ai_provider || 'gemini'} insight
              </p>
            </div>
          </div>
          <button
            type="button"
            className="m8-btn m8-primary"
            disabled={analyzing}
            onClick={onAnalyze}
          >
            <Bot size={15} />
            {analyzing ? 'Analyzing Inventory…' : 'Run Inventory Agent'}
          </button>
        </div>

        {agentReport ? (
          <>
            <p style={{ fontSize: 13, color: '#e6f4f8', margin: 0 }}>
              {explanation.summary}
            </p>
            <div className="m8-ai-grid">
              <div className="m8-ai-box">
                <h4>Stock Problems Detected ({problems.length})</h4>
                {problems.length ? (
                  <ul>
                    {problems.slice(0, 6).map((p, idx) => (
                      <li key={idx}>
                        <strong>{p.problem_type}:</strong> {p.message}
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p>No active low-stock, out-of-stock, or overstock anomalies.</p>
                )}
              </div>

              <div className="m8-ai-box">
                <h4>Demand & Turnover Observations</h4>
                <p>{explanation.demand_observations || 'Demand telemetry ready.'}</p>
                {turnover != null && (
                  <p style={{ marginTop: 6 }}>
                    <strong>Projected 30d Turnover Ratio:</strong> {turnover}x
                  </p>
                )}
              </div>

              <div className="m8-ai-box">
                <h4>Recommended Warehouse Actions</h4>
                <ul>
                  {(explanation.recommended_actions || []).map((a, i) => (
                    <li key={i}>{a}</li>
                  ))}
                </ul>
              </div>

              <div className="m8-ai-box">
                <h4>Data Limitations</h4>
                {(explanation.data_limitations || []).length ? (
                  <ul>
                    {explanation.data_limitations.map((l, i) => (
                      <li key={i}>{l}</li>
                    ))}
                  </ul>
                ) : (
                  <p>All inventory lines have complete SKU and supplier lead-time baselines.</p>
                )}
              </div>
            </div>

            {recommendations.length > 0 && (
              <div style={{ background: 'rgba(255,255,255,.06)', borderRadius: 12, padding: 14 }}>
                <h4 style={{ fontSize: 13, color: '#9cfadd', marginBottom: 10 }}>
                  Agent Replenishment Recommendations ({recommendations.length})
                </h4>
                <div style={{ display: 'grid', gap: 8 }}>
                  {recommendations.map(rec => (
                    <div
                      key={rec.inventory_id}
                      style={{
                        display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between',
                        alignItems: 'center', gap: 10, padding: '8px 10px',
                        background: 'rgba(0,0,0,.22)', borderRadius: 10,
                      }}
                    >
                      <div style={{ fontSize: 12 }}>
                        <strong>{rec.product_name}</strong> ({rec.sku}) · {rec.warehouse_name}
                        <div style={{ color: '#bad2de', marginTop: 2 }}>
                          Avail: {rec.available_quantity} · Pending: {rec.pending_inbound} · Reorder Pt: {rec.computed_reorder_point} ·{' '}
                          <span style={{ color: '#b7fa69' }}>Suggested quantity: {rec.recommended_quantity} units</span> ({rec.basis})
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </>
        ) : (
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13, color: '#bad2de' }}>
            <RefreshCw size={15} /> Run the Inventory Agent to inspect stock risks, demand-aware reorder points, and actionable recommendations.
          </div>
        )}
      </section>

      <div className="m8-grid-2">
        <div className="m8-chart-card">
          <h3>Incoming vs Outgoing Stock</h3>
          <p className="m8-sub">Daily inbound receipts and outbound dispatches across last 14 days</p>
          <div style={{ width: '100%', height: 240 }}>
            <ResponsiveContainer>
              <BarChart data={movementSeries}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e8f0f4" />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} tickFormatter={d => d.slice(5)} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                <Bar dataKey="inbound" name="Inbound" fill="#0891b2" radius={[4, 4, 0, 0]} isAnimationActive={false} />
                <Bar dataKey="outbound" name="Outbound" fill="#007450" radius={[4, 4, 0, 0]} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="m8-chart-card">
          <h3>Stock Health Distribution</h3>
          <p className="m8-sub">Healthy (green), Low Stock (amber), Out of Stock (red)</p>
          <div style={{ width: '100%', height: 240 }}>
            <ResponsiveContainer>
              <PieChart>
                <Pie
                  data={stockDistribution}
                  dataKey="value"
                  nameKey="name"
                  cx="50%"
                  cy="50%"
                  innerRadius={52}
                  outerRadius={82}
                  paddingAngle={3}
                  isAnimationActive={false}
                  label
                >
                  {stockDistribution.map((entry, index) => (
                    <Cell key={entry.name} fill={PIE_COLORS[index % PIE_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
                <Legend />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="m8-chart-card">
          <h3>Product Category Distribution</h3>
          <p className="m8-sub">Total inventory units on hand grouped by category</p>
          <div style={{ width: '100%', height: 240 }}>
            <ResponsiveContainer>
              <BarChart data={categoryDistribution}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e8f0f4" />
                <XAxis dataKey="category" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="units" name="Units on Hand" fill="#008369" radius={[4, 4, 0, 0]} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="m8-chart-card">
          <h3>Inventory Movement & Low-Stock Trend</h3>
          <p className="m8-sub">Movement activity volume {lowStockTrend.length ? 'and active low-stock alert clusters' : 'over 14 days'}</p>
          <div style={{ width: '100%', height: 240 }}>
            <ResponsiveContainer>
              <AreaChart data={lowStockTrend.length ? lowStockTrend : trendSeries}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e8f0f4" />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Area
                  type="monotone"
                  dataKey={lowStockTrend.length ? 'count' : 'volume'}
                  name={lowStockTrend.length ? 'Alerts Raised' : 'Total Units Moved'}
                  stroke="#d97706"
                  fill="#fef3c7"
                  isAnimationActive={false}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="surface">
        <div className="surface-head">
          <h2>{demandFrequent.length ? 'Frequently Ordered Products' : 'Highest Stocked Inventory Lines'}</h2>
          <span className="m8-pill cyan">
            <TrendingUp size={13} /> {turnover != null ? `Turnover ${turnover}x` : 'Inventory Telemetry'}
          </span>
        </div>
        {demandFrequent.length ? (
          <div className="m8-table-wrap">
            <table className="m8-table">
              <thead>
                <tr>
                  <th>Product</th>
                  <th>Orders</th>
                  <th>Total Quantity</th>
                  <th>Revenue / Value (INR)</th>
                </tr>
              </thead>
              <tbody>
                {demandFrequent.map((p, idx) => (
                  <tr key={idx}>
                    <td><strong>{p.name}</strong></td>
                    <td>{number(p.orders || 0)}</td>
                    <td>{number(p.quantity || 0)}</td>
                    <td>{p.revenue != null ? money(Math.round(p.revenue)) : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : topStocked.length ? (
          <div className="m8-table-wrap">
            <table className="m8-table">
              <thead>
                <tr>
                  <th>Product</th>
                  <th>SKU</th>
                  <th>Category</th>
                  <th>Available Stock</th>
                  <th>Unit Value (INR)</th>
                </tr>
              </thead>
              <tbody>
                {topStocked.map(item => (
                  <tr key={item.id}>
                    <td><strong>{item.name}</strong></td>
                    <td>{item.sku}</td>
                    <td>{item.category}</td>
                    <td>{number(item.available_quantity)}</td>
                    <td>{money(Math.round(item.unit_price_inr || 0))}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="wh-no-records">
            <AlertTriangle size={18} /> Frequently ordered product insights appear once order history or stock movements accumulate.
          </div>
        )}
      </div>
    </div>
  )
}
