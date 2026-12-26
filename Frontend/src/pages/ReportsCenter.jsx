import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Activity, Bot, CheckCircle2, Download, FileSpreadsheet, FileText, RefreshCw, XCircle,
} from 'lucide-react'
import { useAuth } from '../context/auth'
import { apiErrorMessage } from '../services/inventoryM8'
import { platformM10Api } from '../services/platformM10'
import './warehouse/warehouse.css'
import './warehouse/inventory.css'

export default function ReportsCenter({ mode = 'reports' }) {
  const { user } = useAuth()
  const role = user?.role || 'warehouse'
  const canViewAgents = role !== 'supplier'

  const [catalog, setCatalog] = useState([])
  const [selectedKey, setSelectedKey] = useState('')
  const [report, setReport] = useState(null)
  const [agentSummary, setAgentSummary] = useState(null)
  const [agentRuns, setAgentRuns] = useState([])
  const [agentFilter, setAgentFilter] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [reloadTick, setReloadTick] = useState(0)
  const reportLoading = Boolean(selectedKey && report?.report_key !== selectedKey)

  const reload = useCallback(() => {
    setLoading(true)
    setReloadTick(t => t + 1)
  }, [])

  useEffect(() => {
    let active = true
    Promise.all([
      platformM10Api.listReportsCatalog(),
      canViewAgents ? platformM10Api.getAgentSummary() : Promise.resolve(null),
      canViewAgents
        ? platformM10Api.listAgentRuns({ agent_name: agentFilter, status: statusFilter, limit: 40 })
        : Promise.resolve({ items: [] }),
    ])
      .then(([catRes, sumRes, runsRes]) => {
        if (!active) return
        const items = catRes.items || []
        setCatalog(items)
        setSelectedKey(prev => (items.length && (!prev || !items.some(i => i.key === prev)) ? items[0].key : prev))
        setAgentSummary(sumRes)
        setAgentRuns(runsRes.items || [])
        setError('')
      })
      .catch(err => {
        if (active) setError(apiErrorMessage(err, 'Failed to load reporting catalog.'))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => { active = false }
  }, [canViewAgents, agentFilter, statusFilter, reloadTick])

  useEffect(() => {
    if (!selectedKey || mode !== 'reports') return
    let active = true
    platformM10Api.getReport(selectedKey)
      .then(res => {
        if (active) {
          setReport(res)
          setError('')
        }
      })
      .catch(err => { if (active) setError(apiErrorMessage(err, 'Could not load report details.')) })
    return () => { active = false }
  }, [selectedKey, mode, reloadTick])

  const baseDashboard = `/dashboard/${role}`
  const reportsHref = role === 'warehouse' ? '/warehouse/reports' : role === 'company' ? '/company/reports-hub' : '/supplier/reports'

  return (
    <div className="m8-shell">
      <div className="page-heading">
        <div>
          <nav aria-label="Breadcrumb" className="breadcrumbs">
            <Link to={baseDashboard}>{role} dashboard</Link>
            <span> / {mode === 'agents' ? '7-Agent Execution Monitor' : 'Reports & Exports Center'}</span>
          </nav>
          <h1>{mode === 'agents' ? 'Unified 7-Agent Execution Monitor' : 'Enterprise Reports & Exports (CSV / PDF)'}</h1>
          <p>Role-scoped MySQL audit exports, agent telemetry, timestamps, and explicit data limitations.</p>
        </div>
        <div className="inline-actions">
          <button type="button" className="m8-btn" onClick={reload} disabled={loading}>
            <RefreshCw size={15} /> Refresh
          </button>
          {role === 'warehouse' && (
            <>
              <Link className={`m8-btn ${mode === 'reports' ? 'primary' : ''}`} to="/warehouse/reports">
                <FileText size={15} /> Reports Center
              </Link>
              <Link className={`m8-btn ${mode === 'agents' ? 'primary' : ''}`} to="/warehouse/agents">
                <Bot size={15} /> Agent Monitor
              </Link>
            </>
          )}
        </div>
      </div>

      {error && <p className="auth-error" role="alert">{error}</p>}

      {mode === 'reports' && (
        <>
          <section className="m8-tabs" aria-label="Available reports">
            {catalog.map(item => (
              <button
                key={item.key}
                type="button"
                className={`m8-btn ${selectedKey === item.key ? 'primary' : ''}`}
                onClick={() => setSelectedKey(item.key)}
              >
                <FileSpreadsheet size={14} /> {item.title}
              </button>
            ))}
          </section>

          {reportLoading && <p role="status" style={{ fontSize: 13, color: 'var(--muted)' }}>Loading report…</p>}

          {report && (
            <section className="surface" style={{ padding: 20 }}>
              <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 12, marginBottom: 14 }}>
                <div>
                  <h2 style={{ fontSize: 17, fontWeight: 800 }}>{report.title}</h2>
                  <p style={{ fontSize: 12, color: 'var(--muted)', margin: 0 }}>
                    Organization: <strong>{report.organization}</strong> · Role: {report.role} · Generated: {report.generated_at}
                  </p>
                </div>
                <div className="m8-actions">
                  <a
                    className="m8-btn cyan"
                    href={platformM10Api.exportUrl(report.report_key, 'csv')}
                    download={`${report.report_key}-report.csv`}
                  >
                    <Download size={14} /> Export CSV
                  </a>
                  <a
                    className="m8-btn primary"
                    href={platformM10Api.exportUrl(report.report_key, 'pdf')}
                    download={`${report.report_key}-report.pdf`}
                  >
                    <Download size={14} /> Export PDF
                  </a>
                </div>
              </div>

              {report.summary && Object.keys(report.summary).length > 0 && (
                <div className="m8-kpis" style={{ marginBottom: 16 }}>
                  {Object.entries(report.summary).map(([k, v]) => (
                    <div key={k} className="m8-kpi">
                      <div className="m8-kpi-head">{k.replaceAll('_', ' ')}</div>
                      <strong>{v == null ? '—' : String(v)}</strong>
                    </div>
                  ))}
                </div>
              )}

              <div className="m8-table-wrap">
                <table className="m8-table">
                  <thead>
                    <tr>{report.columns.map(c => <th key={c}>{c}</th>)}</tr>
                  </thead>
                  <tbody>
                    {report.rows.map((r, i) => (
                      <tr key={i}>{r.map((cell, j) => <td key={j}>{cell}</td>)}</tr>
                    ))}
                    {!report.rows.length && (
                      <tr><td colSpan={Math.max(1, report.columns.length)} style={{ textAlign: 'center', padding: 24, color: 'var(--muted)' }}>No records in this report scope yet.</td></tr>
                    )}
                  </tbody>
                </table>
              </div>

              {report.data_limitations?.length > 0 && (
                <div style={{ marginTop: 14, fontSize: 12, color: '#475569' }}>
                  <strong>Data Notes &amp; Limitations:</strong> {report.data_limitations.join(' ')}
                </div>
              )}
            </section>
          )}
        </>
      )}

      {mode === 'agents' && canViewAgents && (
        <div className="m8-shell">
          <section className="m8-kpis" aria-label="Agent execution KPIs">
            <div className="m8-kpi">
              <div className="m8-kpi-head">Total Tracked Runs</div>
              <strong>{agentSummary?.total_runs ?? 0}</strong>
              <small>Coordinator, Inventory &amp; Slotting</small>
            </div>
            <div className="m8-kpi">
              <div className="m8-kpi-head">Completed <span className="m8-pill green">OK</span></div>
              <strong>{agentSummary?.completed_runs ?? 0}</strong>
              <small>Verified successful runs</small>
            </div>
            <div className="m8-kpi">
              <div className="m8-kpi-head">Failed <span className="m8-pill red">Error</span></div>
              <strong>{agentSummary?.failed_runs ?? 0}</strong>
              <small>Sanitized timeout/error audits</small>
            </div>
            <div className="m8-kpi">
              <div className="m8-kpi-head">Active Workflows <span className="m8-pill cyan">LangGraph</span></div>
              <strong>{(agentSummary?.agents || []).length}</strong>
              <small>Distinct agent pipelines tracked</small>
            </div>
          </section>

          <section className="surface">
            <div className="m8-toolbar">
              <h2 style={{ fontSize: 15, fontWeight: 800, marginRight: 'auto' }}>Agent Run Ledger ({agentRuns.length})</h2>
              <select className="m8-select" aria-label="Filter agent" value={agentFilter} onChange={e => setAgentFilter(e.target.value)}>
                <option value="">All Agents</option>
                <option value="Coordinator Agent">Coordinator Agent</option>
                <option value="Inventory Management Agent">Inventory Management Agent</option>
                <option value="Product Slotting Optimization Agent">Product Slotting Optimization Agent</option>
              </select>
              <select className="m8-select" aria-label="Filter status" value={statusFilter} onChange={e => setStatusFilter(e.target.value)}>
                <option value="">All Statuses</option>
                <option value="Completed">Completed</option>
                <option value="Failed">Failed</option>
                <option value="Running">Running</option>
                <option value="Pending">Pending</option>
              </select>
              <Link className="m8-btn" to={reportsHref}><Activity size={14} /> Open Reports</Link>
            </div>
            <div className="m8-table-wrap">
              <table className="m8-table">
                <thead>
                  <tr><th>Run ID</th><th>Agent</th><th>Workflow</th><th>Status</th><th>Model / Mode</th><th>Duration</th><th>Execution Steps</th><th>Timestamp</th></tr>
                </thead>
                <tbody>
                  {agentRuns.map(run => (
                    <tr key={run.id}>
                      <td><strong>#{run.id}</strong></td>
                      <td><strong>{run.agent_name}</strong></td>
                      <td>{run.workflow_type}</td>
                      <td>
                        <span className={`m8-pill ${run.status === 'Completed' ? 'green' : run.status === 'Failed' ? 'red' : 'amber'}`}>
                          {run.status === 'Completed' ? <CheckCircle2 size={12} /> : <XCircle size={12} />} {run.status}
                        </span>
                      </td>
                      <td>{run.model_version}</td>
                      <td>{run.duration_ms} ms</td>
                      <td>
                        {(run.steps || []).map(st => (
                          <div key={st.id} style={{ fontSize: 11 }}>
                            {st.step_order}. {st.step_name}: <strong>{st.status}</strong> ({st.detail})
                          </div>
                        ))}
                      </td>
                      <td>{run.started_at}</td>
                    </tr>
                  ))}
                  {!agentRuns.length && (
                    <tr><td colSpan={8} style={{ textAlign: 'center', padding: 26, color: 'var(--muted)' }}>Run Location Planning, Inventory Agent, or Product Slotting to log agent runs.</td></tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}
    </div>
  )
}
