import {
  Bar, BarChart, CartesianGrid, Cell, Legend, Pie, PieChart,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { number } from '../../utils/format'

const OCC_COLORS = ['#16a34a', '#2563eb', '#dc2626', '#64748b']

export default function SlottingAnalyticsPanel({
  activeRun,
  metricsView,
  bins = [],
  runs = [],
  onSelectRun,
}) {
  const m = activeRun?.metrics || metricsView?.run?.metrics
  const beforeAfterUtil = m
    ? [
        { stage: 'Current Actual', utilization_pct: m.current_utilization_pct },
        { stage: 'Simulated Proposed', utilization_pct: m.proposed_utilization_pct },
      ]
    : []

  const beforeAfterDist = m
    ? [
        { stage: 'Current Actual', distance: m.current_picking_distance },
        { stage: 'Simulated Proposed', distance: m.proposed_picking_distance },
      ]
    : []

  const zoneData = metricsView?.zone_utilization || []
  const abcData = metricsView?.abc_distribution || []
  const occupancyPie = [
    { name: 'Available', value: bins.filter(b => b.status === 'Available' && b.occupied_quantity === 0).length },
    { name: 'Partially Occupied', value: bins.filter(b => b.occupied_quantity > 0 && b.status !== 'Full').length },
    { name: 'Full', value: bins.filter(b => b.status === 'Full').length },
    { name: 'Blocked', value: bins.filter(b => ['Blocked', 'Maintenance'].includes(b.status)).length },
  ].filter(d => d.value > 0)

  return (
    <div className="m8-shell">
      <div className="surface" style={{ padding: 16 }}>
        <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 10, marginBottom: 12 }}>
          <div>
            <h2 style={{ fontSize: 16, fontWeight: 800 }}>Slotting Performance: Actual vs Simulated Estimates</h2>
            <p style={{ fontSize: 12, color: 'var(--muted)', margin: 0 }}>
              Simulation figures reflect model estimates prior to physical relocation; worker productivity is only recorded from confirmed movement tasks.
            </p>
          </div>
          <div className="m8-actions">
            <span className="m9-tag-actual">Actual Measured</span>
            <span className="m9-tag-sim">Simulated Estimate</span>
            <span className="m9-tag-conf">Confirmed Moves</span>
          </div>
        </div>

        {m ? (
          <div className="m8-kpis">
            <div className="m8-kpi">
              <div className="m8-kpi-head">Current Utilization <span className="m9-tag-actual">Actual</span></div>
              <strong>{m.current_utilization_pct}%</strong>
              <small>Across {m.total_locations} bins</small>
            </div>
            <div className="m8-kpi">
              <div className="m8-kpi-head">Proposed Utilization <span className="m9-tag-sim">Sim</span></div>
              <strong>{m.proposed_utilization_pct}%</strong>
              <small>{m.feasible_recommendations} feasible · {m.unassigned_products} unassigned</small>
            </div>
            <div className="m8-kpi">
              <div className="m8-kpi-head">Demand-Weighted Dist <span className="m9-tag-sim">Est.</span></div>
              <strong>{number(Math.round(m.proposed_picking_distance))} m</strong>
              <small>From {number(Math.round(m.current_picking_distance))} m ({m.distance_improvement_pct}% change)</small>
            </div>
            <div className="m8-kpi">
              <div className="m8-kpi-head">Confirmed Dist Saved <span className="m9-tag-conf">Confirmed</span></div>
              <strong>{number(Math.round(m.confirmed_distance_saved))} m</strong>
              <small>Realized via completed moves</small>
            </div>
          </div>
        ) : (
          <p style={{ color: 'var(--muted)', fontSize: 13 }}>Run slotting optimization to populate before/after comparisons.</p>
        )}
      </div>

      <div className="m8-grid-2">
        <div className="m8-chart-card">
          <h3>Storage Utilization: Before vs After (%)</h3>
          <p className="m8-sub">Actual current occupancy vs simulated optimization allocation</p>
          <div style={{ width: '100%', height: 230 }}>
            <ResponsiveContainer>
              <BarChart data={beforeAfterUtil}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e8f0f4" />
                <XAxis dataKey="stage" tick={{ fontSize: 11 }} />
                <YAxis unit="%" tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="utilization_pct" name="Utilization %" fill="#008369" radius={[4, 4, 0, 0]} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="m8-chart-card">
          <h3>Demand-Weighted Picking Distance (m)</h3>
          <p className="m8-sub">Dijkstra walkable aisle distance from Dispatch Bay</p>
          <div style={{ width: '100%', height: 230 }}>
            <ResponsiveContainer>
              <BarChart data={beforeAfterDist}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e8f0f4" />
                <XAxis dataKey="stage" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="distance" name="Weighted Distance (m)" fill="#0891b2" radius={[4, 4, 0, 0]} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="m8-chart-card">
          <h3>Zone Storage Utilization</h3>
          <p className="m8-sub">Average bin volume occupancy across warehouse zones</p>
          <div style={{ width: '100%', height: 230 }}>
            <ResponsiveContainer>
              <BarChart data={zoneData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e8f0f4" />
                <XAxis dataKey="zone" tick={{ fontSize: 11 }} />
                <YAxis unit="%" tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="utilization_pct" name="Avg Vol %" fill="#6366f1" radius={[4, 4, 0, 0]} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="m8-chart-card">
          <h3>Storage Occupancy & ABC Classification</h3>
          <p className="m8-sub">Bin states alongside analyzed ABC SKU split</p>
          <div style={{ width: '100%', height: 230 }}>
            <ResponsiveContainer>
              <PieChart>
                <Pie data={occupancyPie} dataKey="value" nameKey="name" cx="50%" cy="50%" innerRadius={48} outerRadius={78} isAnimationActive={false} label>
                  {occupancyPie.map((entry, idx) => (
                    <Cell key={entry.name} fill={OCC_COLORS[idx % OCC_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
                <Legend />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {abcData.length > 0 && (
        <div className="surface" style={{ padding: 16 }}>
          <h3 style={{ fontSize: 14, fontWeight: 800, marginBottom: 10 }}>ABC Classification Summary</h3>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12 }}>
            {abcData.map(item => (
              <div key={item.abc_class} className="m8-kpi" style={{ flex: '1 1 140px' }}>
                <div className="m8-kpi-head">{item.abc_class}</div>
                <strong>{number(item.count)}</strong>
                <small>Recommended slots</small>
              </div>
            ))}
          </div>
        </div>
      )}

      {runs.length > 0 && (
        <section className="surface">
          <div className="surface-head"><h2>Optimization Run History ({runs.length})</h2></div>
          <div className="m8-table-wrap">
            <table className="m8-table">
              <thead>
                <tr><th>Run</th><th>Status</th><th>Feasible / Unassigned</th><th>Est. Distance Change</th><th>Confirmed Saved</th><th>Created</th><th>Inspect</th></tr>
              </thead>
              <tbody>
                {runs.map(r => (
                  <tr key={r.id}>
                    <td><strong>#{r.id}</strong></td>
                    <td><span className={`m8-pill ${r.status === 'Completed' ? 'green' : 'red'}`}>{r.status}</span></td>
                    <td>{r.feasible_recommendations} / {r.unassigned_count}</td>
                    <td>{r.metrics ? `${r.metrics.distance_improvement_pct}%` : '—'}</td>
                    <td>{r.metrics ? `${r.metrics.confirmed_distance_saved} m` : '0 m'}</td>
                    <td>{r.created_at}</td>
                    <td>
                      {onSelectRun && (
                        <button type="button" className="m8-btn" onClick={() => onSelectRun(r)}>Inspect</button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  )
}
