import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Activity, ArrowDown, ArrowUp, ArrowUpDown, ChevronRight, Clock,
  MapPin, Navigation, RefreshCw, Route, Search, ShieldCheck,
} from 'lucide-react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useWorkspace } from '../../context/workspace'
import { loadAccessibility } from '../../services/accessibility'
import AccessibilityMap from './AccessibilityMap'
import './warehouse.css'
import './population.css'
import './accessibility.css'

const THRESHOLDS = [60, 90, 120, 180]

function formatDuration(minutes) {
  if (minutes == null) return '—'
  if (minutes < 60) return `${minutes} min`
  const h = Math.floor(minutes / 60)
  const m = Math.round(minutes % 60)
  return m ? `${h}h ${m}m` : `${h}h`
}

function statusBadge(status) {
  const cls = ['Optimal', 'Good', 'Ready'].includes(status) ? 'good'
    : ['Moderate', 'Partial'].includes(status) ? 'info'
    : ['Limited'].includes(status) ? 'warn'
    : 'bad'
  return <span className={'badge ' + cls}>{status}</span>
}

function Stats({ view }) {
  const { sites, layers } = view
  const scored = sites.filter(s => s.accessibility_score != null)
  const best = scored[0] || null
  const withDist = sites.filter(s => s.avg_distance_km != null)
  const avgDist = withDist.length
    ? (withDist.reduce((acc, s) => acc + s.avg_distance_km, 0) / withDist.length).toFixed(1)
    : null
  const avgTime = withDist.length
    ? Math.round((withDist.reduce((acc, s) => acc + s.avg_travel_time_min, 0) / withDist.length) * 10) / 10
    : null

  const items = [
    [
      Navigation,
      'Top accessibility score',
      best ? `${best.accessibility_score}/100` : '—',
      best ? `${best.candidate_name} · ${best.city}` : 'Route inputs incomplete',
    ],
    [
      Route,
      'Average road distance',
      avgDist != null ? `${avgDist} km` : '—',
      `Across ${layers.roads.length} road${layers.roads.length === 1 ? '' : 's'} & ${layers.customers.length} customers`,
    ],
    [
      Clock,
      'Average travel time',
      formatDuration(avgTime),
      `Threshold: ${view.max_time_min} min (${formatDuration(view.max_time_min)})`,
    ],
    [
      ShieldCheck,
      'Customer region coverage',
      best?.coverage_pct != null ? `${best.coverage_pct}%` : '—',
      best ? `${best.covered_customers} of ${best.total_customers} regions within ${view.max_time_min} min` : 'No evaluated customer routes',
    ],
  ]

  return (
    <div className="wh-stats pa-stats">
      {items.map(([Icon, label, value, note]) => (
        <section className="surface wh-stat" key={label}>
          <div><h2>{label}</h2><span><Icon size={19} /></span></div>
          <strong>{value}</strong>
          <small>{note}</small>
        </section>
      ))}
    </div>
  )
}

function CandidateDetails({ site, routes, maxTimeMin }) {
  const score = site?.accessibility_score
  const siteRoutes = site ? routes.filter(r => r.candidate_id === site.candidate_id) : []
  return (
    <aside className="surface pa-details" aria-label="Candidate location details">
      <div className="pa-score" aria-live="polite">
        <h2>Accessibility score</h2>
        <div>
          <div className="pa-gauge" role="img" aria-label={score == null ? 'Score unavailable' : `Score ${score} out of 100`}>
            <svg viewBox="0 0 100 100" aria-hidden="true">
              <circle cx="50" cy="50" r="43" stroke="#ffffff24" />
              {score != null && <circle cx="50" cy="50" r="43" pathLength="100" stroke="#8be04f" strokeDasharray={`${score} 100`} />}
            </svg>
            <strong>{score ?? '—'}</strong>
            <small>out of 100</small>
          </div>
          {site ? (
            <div>
              <b>{site.candidate_name}</b>
              <p>{site.city} · {site.region_code}</p>
              <p>Highway connectivity: {site.highway_connectivity_score != null ? `${site.highway_connectivity_score}/100` : 'Unavailable'}</p>
              <p>Coverage: {site.total_customers ? `${site.covered_customers}/${site.total_customers} regions (${site.coverage_pct}%)` : 'No customers'}</p>
            </div>
          ) : (
            <p>Select a candidate location on the map or table.</p>
          )}
        </div>
      </div>

      <section className="pa-agent">
        <h2><Activity size={17} /> Connectivity &amp; routing</h2>
        <dl>
          <dt>Nearest highway</dt>
          <dd>{site?.nearest_highway ? `${site.nearest_highway.road_name} (${site.nearest_highway.road_type})` : 'None uploaded'}</dd>
          <dt>Highway access</dt>
          <dd>{site?.nearest_highway ? `${site.nearest_highway.distance_km} km` : '—'}</dd>
          <dt>Avg. customer distance</dt>
          <dd>{site?.avg_distance_km != null ? `${site.avg_distance_km} km` : '—'}</dd>
          <dt>Avg. travel time</dt>
          <dd>{formatDuration(site?.avg_travel_time_min)}</dd>
          <dt>Threshold</dt>
          <dd>{maxTimeMin} min</dd>
        </dl>
      </section>

      <div className="aa-routes-box">
        <h3>Customer region routes ({siteRoutes.length})</h3>
        {siteRoutes.length ? (
          <div className="aa-routes-list">
            {siteRoutes.map(r => (
              <div className="aa-route-row" key={`${r.candidate_id}-${r.customer_id}`}>
                <div>
                  <b>{r.customer_name}</b>
                  <span>{r.customer_location} · {r.used_road_network ? 'Road network' : 'Local connector'}</span>
                </div>
                <div style={{ textAlign: 'right' }}>
                  <b>{r.distance_km} km · {formatDuration(r.travel_time_min)}</b>
                  <span className={'badge ' + (r.within_threshold ? 'good' : 'warn')}>
                    {r.within_threshold ? 'Within threshold' : 'Over threshold'}
                  </span>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <p className="muted" style={{ margin: 0 }}>Route distances and travel times require customer locations.</p>
        )}
      </div>
    </aside>
  )
}

function AnalysisCharts({ sites }) {
  const chartData = sites.slice(0, 8).map(s => ({
    name: s.candidate_name.length > 14 ? s.candidate_name.slice(0, 13) + '…' : s.candidate_name,
    distance: s.avg_distance_km ?? 0,
    time: s.avg_travel_time_min ?? 0,
  }))
  const hasRoutes = sites.some(s => s.avg_distance_km != null)
  return (
    <div className="aa-charts">
      <section className="surface padded" aria-label="Distance analysis">
        <div className="surface-head" style={{ padding: '0 0 12px' }}>
          <div>
            <h2>Distance analysis</h2>
            <p className="muted" style={{ margin: '3px 0 0' }}>Average road distance to customer regions (km)</p>
          </div>
        </div>
        {hasRoutes ? (
          <ResponsiveContainer width="100%" minWidth={0} height={220}>
            <BarChart data={chartData} margin={{ left: 6, right: 16, top: 16, bottom: 6 }}>
              <CartesianGrid strokeDasharray="3 5" vertical={false} stroke="#dce7eb" />
              <XAxis dataKey="name" tick={{ fill: '#50647a', fontSize: 11 }} axisLine={false} tickLine={false} />
              <YAxis tick={{ fill: '#50647a', fontSize: 11 }} axisLine={false} tickLine={false} unit=" km" width={66} />
              <Tooltip />
              <Bar dataKey="distance" name="Road distance (km)" fill="#008268" radius={[5, 5, 0, 0]} maxBarSize={36} isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        ) : <p className="muted" style={{ margin: 0 }}>Route distance chart will appear once candidate and customer coordinates are present.</p>}
      </section>

      <section className="surface padded" aria-label="Travel time analysis">
        <div className="surface-head" style={{ padding: '0 0 12px' }}>
          <div>
            <h2>Travel time analysis</h2>
            <p className="muted" style={{ margin: '3px 0 0' }}>Average estimated travel time by candidate (min)</p>
          </div>
        </div>
        {hasRoutes ? (
          <ResponsiveContainer width="100%" minWidth={0} height={220}>
            <BarChart data={chartData} margin={{ left: 6, right: 16, top: 16, bottom: 6 }}>
              <CartesianGrid strokeDasharray="3 5" vertical={false} stroke="#dce7eb" />
              <XAxis dataKey="name" tick={{ fill: '#50647a', fontSize: 11 }} axisLine={false} tickLine={false} />
              <YAxis tick={{ fill: '#50647a', fontSize: 11 }} axisLine={false} tickLine={false} unit=" m" width={60} />
              <Tooltip />
              <Bar dataKey="time" name="Travel time (min)" fill="#0878bc" radius={[5, 5, 0, 0]} maxBarSize={36} isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        ) : <p className="muted" style={{ margin: 0 }}>Travel time chart will appear once candidate and customer coordinates are present.</p>}
      </section>
    </div>
  )
}

function ComparisonTable({ sites, selectedId, onSelect }) {
  const [query, setQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [sort, setSort] = useState('accessibility_score')
  const [asc, setAsc] = useState(false)
  const [page, setPage] = useState(0)

  const columns = [
    ['candidate_name', 'Candidate location'],
    ['nearest_highway', 'Nearest highway'],
    ['avg_distance_km', 'Distance'],
    ['avg_travel_time_min', 'Estimated travel time'],
    ['accessibility_score', 'Accessibility score'],
    ['status', 'Status'],
  ]

  const filtered = sites.filter(s => {
    if (statusFilter && s.status !== statusFilter) return false
    const q = query.trim().toLowerCase()
    if (!q) return true
    return [s.candidate_name, s.city, s.nearest_highway?.road_name, s.status]
      .filter(Boolean).join(' ').toLowerCase().includes(q)
  })

  filtered.sort((a, b) => {
    const val = (item, key) => key === 'nearest_highway' ? (item.nearest_highway?.road_name ?? null) : item[key]
    const av = val(a, sort)
    const bv = val(b, sort)
    if (av == null || bv == null) return Number(av == null) - Number(bv == null)
    const delta = typeof av === 'string' ? av.localeCompare(bv, 'en-IN') : av - bv
    return asc ? delta : -delta
  })

  function toggleSort(key) {
    setPage(0)
    setAsc(key === sort ? !asc : ['candidate_name', 'nearest_highway', 'status'].includes(key))
    setSort(key)
  }

  const safePage = page * 10 >= filtered.length ? 0 : page
  const start = safePage * 10
  const pageRows = filtered.slice(start, start + 10)
  const statuses = [...new Set([...sites.map(s => s.status), ...(statusFilter ? [statusFilter] : [])])]

  return (
    <section className="surface records aa-table" aria-label="Location comparison">
      <div className="surface-head">
        <div>
          <h2>Location comparison</h2>
          <p className="muted" style={{ margin: '3px 0 0' }}>{filtered.length} of {sites.length} candidate locations · Ranked by road accessibility</p>
        </div>
        <div className="filters">
          <label><Search size={16} />
            <input type="search" aria-label="Search candidate locations" placeholder="Candidate, city or highway"
              value={query} onChange={e => { setQuery(e.target.value); setPage(0) }} />
          </label>
          <select aria-label="Filter by accessibility status" value={statusFilter}
            onChange={e => { setStatusFilter(e.target.value); setPage(0) }}>
            <option value="">All statuses</option>
            {statuses.map(st => <option key={st} value={st}>{st}</option>)}
          </select>
        </div>
      </div>

      {pageRows.length ? (
        <div className="scroll-table">
          <table>
            <thead>
              <tr>
                {columns.map(([key, label]) => {
                  const Icon = key !== sort ? ArrowUpDown : asc ? ArrowUp : ArrowDown
                  return (
                    <th key={key} aria-sort={key !== sort ? 'none' : asc ? 'ascending' : 'descending'}>
                      <button type="button" onClick={() => toggleSort(key)}>{label} <Icon size={13} /></button>
                    </th>
                  )
                })}
              </tr>
            </thead>
            <tbody>
              {pageRows.map(site => (
                <tr key={site.candidate_id} className={site.candidate_id === selectedId ? 'aa-active' : ''}>
                  <td data-label="Candidate location">
                    <button type="button" className="text-action" aria-pressed={site.candidate_id === selectedId}
                      onClick={() => onSelect(site.candidate_id)}>
                      <MapPin size={14} style={{ display: 'inline', marginRight: 5 }} />
                      {site.candidate_name}
                      <small>{site.city} · {site.region_code}</small>
                    </button>
                  </td>
                  <td data-label="Nearest highway">
                    {site.nearest_highway
                      ? <>{site.nearest_highway.road_name}<small>{site.nearest_highway.road_type} · {site.nearest_highway.distance_km} km away</small></>
                      : 'None uploaded'}
                  </td>
                  <td data-label="Distance">
                    {site.avg_distance_km != null ? `${site.avg_distance_km} km` : '—'}
                  </td>
                  <td data-label="Estimated travel time">
                    {formatDuration(site.avg_travel_time_min)}
                  </td>
                  <td data-label="Accessibility score">
                    {site.accessibility_score == null ? 'Unscored' : (
                      <div className="pa-score-bar">
                        <meter min="0" max="100" value={site.accessibility_score} aria-label={site.candidate_name + ' accessibility score'} />
                        <b>{site.accessibility_score}/100</b>
                      </div>
                    )}
                  </td>
                  <td data-label="Status">{statusBadge(site.status)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="padded muted">{sites.length ? 'No matching candidate locations.' : 'No candidate locations found. Add Candidate location records in Geographic Data.'}</p>
      )}

      {filtered.length > 10 && (
        <div className="surface-head">
          <button type="button" className="text-action" disabled={!safePage} onClick={() => setPage(Math.max(0, safePage - 1))}>Previous</button>
          <span>{start + 1}–{Math.min(start + 10, filtered.length)} of {filtered.length}</span>
          <button type="button" className="text-action" disabled={start + 10 >= filtered.length} onClick={() => setPage(safePage + 1)}>Next</button>
        </div>
      )}
    </section>
  )
}

export default function AccessibilityAnalysis() {
  const { href } = useWorkspace()
  const [maxTimeMin, setMaxTimeMin] = useState(120)
  const [reloadTick, setReloadTick] = useState(0)
  const [state, setState] = useState({ loading: true, view: null, error: false })
  const [selectedId, setSelectedId] = useState(null)

  useEffect(() => {
    const controller = new AbortController()
    loadAccessibility(maxTimeMin, controller.signal)
      .then(view => {
        if (controller.signal.aborted) return
        setState({ loading: false, view, error: false })
        setSelectedId(prev => view.sites.some(s => s.candidate_id === prev) ? prev : (view.sites[0]?.candidate_id ?? null))
      })
      .catch(() => {
        if (!controller.signal.aborted) setState({ loading: false, view: null, error: true })
      })
    return () => controller.abort()
  }, [maxTimeMin, reloadTick])

  const retry = () => {
    setReloadTick(t => t + 1)
  }

  const { loading, view, error } = state
  const selectedSite = view?.sites.find(s => s.candidate_id === selectedId) || view?.sites[0] || null

  return (
    <>
      <div className="page-heading">
        <div>
          <nav aria-label="Breadcrumb" className="breadcrumbs">
            <Link to={href()}>Warehouse dashboard</Link><ChevronRight size={14} />
            <Link to={href('planning')}>Location Planning</Link><ChevronRight size={14} />
            <span aria-current="page">Accessibility Analysis</span>
          </nav>
          <h1>Accessibility Analysis</h1>
          <p>Road-network distance, travel time, and highway connectivity calculated by FastAPI</p>
        </div>
        <div className="inline-actions">
          <Link className="text-action" to={href('data-geographic')}>Candidate sites</Link>
          <button type="button" className="wh-refresh" aria-label="Refresh accessibility" disabled={loading} onClick={retry}>
            <RefreshCw size={17} />
          </button>
        </div>
      </div>

      <div className="aa-controls">
        <div>
          <b>Road network routing &amp; connectivity</b>
          <div style={{ fontSize: 12, marginTop: 2 }}>
            {view?.reason || 'Evaluates shortest travel-time routes across uploaded highways, secondary roads, and customer regions.'}
          </div>
        </div>
        <label>
          Max travel time threshold
          <select aria-label="Max travel time threshold" value={maxTimeMin}
            onChange={e => setMaxTimeMin(Number(e.target.value))}>
            {THRESHOLDS.map(m => <option key={m} value={m}>{m} min ({formatDuration(m)})</option>)}
          </select>
        </label>
      </div>

      {error ? (
        <div className="surface padded" role="alert">
          Could not load accessibility analysis from FastAPI. <button type="button" className="text-action" onClick={retry}>Retry</button>
        </div>
      ) : loading || !view ? (
        <p role="status">Loading accessibility analysis…</p>
      ) : (
        <>
          <Stats view={view} />
          <div className="aa-grid">
            <AccessibilityMap view={view} selectedId={selectedSite?.candidate_id} onSelect={setSelectedId} />
            <CandidateDetails site={selectedSite} routes={view.routes} maxTimeMin={view.max_time_min} />
          </div>
          <AnalysisCharts sites={view.sites} />
          <ComparisonTable sites={view.sites} selectedId={selectedSite?.candidate_id} onSelect={setSelectedId} />
        </>
      )}
    </>
  )
}
