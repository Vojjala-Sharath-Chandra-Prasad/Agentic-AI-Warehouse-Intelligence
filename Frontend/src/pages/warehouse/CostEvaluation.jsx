import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Activity, ArrowDown, ArrowUp, ArrowUpDown, Building2, CheckSquare,
  ChevronRight, IndianRupee, Landmark, MapPin, RefreshCw, Search, ShieldCheck,
} from 'lucide-react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useWorkspace } from '../../context/workspace'
import { loadCostEvaluation } from '../../services/costEvaluation'
import { money, number, units } from '../../utils/format'
import './warehouse.css'
import './population.css'
import './cost.css'

const AREA_OPTIONS = [2500, 5000, 10000, 20000]

function inrCompact(value) {
  if (value == null) return '—'
  if (value >= 1e7) return `₹${(value / 1e7).toFixed(2)} Cr`
  if (value >= 1e5) return `₹${(value / 1e5).toFixed(2)} L`
  return money(Math.round(value))
}

function inrAxis(value) {
  if (value >= 1e7) return `₹${(value / 1e7).toFixed(1)}Cr`
  if (value >= 1e5) return `₹${(value / 1e5).toFixed(0)}L`
  if (value >= 1e3) return `₹${(value / 1e3).toFixed(0)}k`
  return `₹${value}`
}

function statusBadge(status) {
  const cls = ['Recommended', 'Suitable', 'Available', 'Ready'].includes(status) ? 'good'
    : ['Moderate', 'Partial'].includes(status) ? 'info'
    : ['Constrained', 'Limited area', 'High cost'].includes(status) ? 'warn'
    : 'bad'
  return <span className={'badge ' + cls}>{status}</span>
}

function Stats({ view }) {
  const { summary } = view
  const low = summary.lowest_cost_location
  const best = summary.highest_suitability_location
  const items = [
    [
      Landmark,
      'Average land cost',
      summary.avg_land_cost_inr_sqm != null ? `${money(Math.round(summary.avg_land_cost_inr_sqm))} / m²` : '—',
      summary.evaluated_count ? `Across ${summary.evaluated_count} evaluated land parcel${summary.evaluated_count === 1 ? '' : 's'}` : 'Add Land & Rental Cost Data',
    ],
    [
      IndianRupee,
      'Average rental cost',
      summary.avg_rental_cost_inr_sqm_month != null ? `${money(Math.round(summary.avg_rental_cost_inr_sqm_month))} / m²` : '—',
      `Per month · Target facility ${units(view.target_area_m2)}`,
    ],
    [
      Building2,
      'Lowest-cost location',
      low ? low.candidate_name : '—',
      low ? `${low.city} · Est. CapEx ${inrCompact(low.establishment_cost_inr)}` : 'No matched land parcel costs yet',
    ],
    [
      ShieldCheck,
      'Highest-suitability location',
      best ? best.candidate_name : '—',
      best ? `${best.city} · Suitability ${best.suitability_score}/100` : 'No evaluated candidate suitability score',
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

function LocationEvaluation({ site, targetAreaM2 }) {
  const score = site?.suitability_score
  return (
    <aside className="surface pa-details" aria-label="Location evaluation details">
      <div className="pa-score" aria-live="polite">
        <h2>Location suitability score</h2>
        <div>
          <div className="pa-gauge" role="img" aria-label={score == null ? 'Suitability unavailable' : `Suitability ${score} out of 100`}>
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
              <p>Cost score: {site.cost_score != null ? `${site.cost_score}/100` : 'Unavailable'}</p>
              <p>Status: {site.evaluation_status}</p>
            </div>
          ) : (
            <p>Select a candidate location to inspect evaluation details.</p>
          )}
        </div>
      </div>

      <div className="ce-eval-meta">
        <div className="ce-eval-tile">
          <span>Land availability</span>
          <b>{site ? statusBadge(site.land_availability) : '—'}</b>
        </div>
        <div className="ce-eval-tile">
          <span>Land area</span>
          <b>{site?.land_area_m2 != null ? `${units(site.land_area_m2)}${site.zoning ? ` · ${site.zoning}` : ''}` : 'Unavailable'}</b>
        </div>
        <div className="ce-eval-tile">
          <span>Cost score</span>
          <b>{site?.cost_score != null ? `${site.cost_score}/100` : '—'}</b>
        </div>
        <div className="ce-eval-tile">
          <span>Evaluation status</span>
          <b>{site ? statusBadge(site.evaluation_status) : '—'}</b>
        </div>
      </div>

      <section className="pa-agent">
        <h2><Activity size={17} /> Agent factor breakdown</h2>
        <dl>
          <dt>Land parcel</dt>
          <dd>{site?.land_location ? `${site.land_location} (${site.site_code})` : 'No matched parcel'}</dd>
          <dt>Target facility area</dt>
          <dd>{units(targetAreaM2)}</dd>
          <dt>Area &amp; zoning score</dt>
          <dd>{site?.area_score != null ? `${site.area_score}/100` : '—'}</dd>
          <dt>Connectivity signal</dt>
          <dd>{site?.connectivity_score != null ? `${site.connectivity_score}/100` : '—'}</dd>
          <dt>Market proximity</dt>
          <dd>{site?.market_score != null ? `${site.market_score}/100` : '—'}</dd>
        </dl>
      </section>
    </aside>
  )
}

function SideBySideComparison({ sites, compareIds, onRemove, onClear }) {
  const selected = sites.filter(s => compareIds.includes(s.candidate_id))
  return (
    <section className="surface padded" aria-label="Side by side comparison">
      <div className="surface-head" style={{ padding: 0 }}>
        <div>
          <h2>Side-by-side candidate comparison</h2>
          <p className="muted" style={{ margin: '3px 0 0' }}>
            {selected.length
              ? `Comparing ${selected.length} selected candidate location${selected.length === 1 ? '' : 's'} (INR ₹ · agent scores)`
              : 'Select two or more candidates in the table below to compare cost and suitability side by side.'}
          </p>
        </div>
        {selected.length > 0 && (
          <button type="button" className="text-action" onClick={onClear}>Clear selection</button>
        )}
      </div>
      {selected.length > 0 && (
        <div className="ce-side-grid">
          {selected.map(site => (
            <article className="ce-compare-card" key={site.candidate_id}>
              <header>
                <div>
                  <h3>{site.candidate_name}</h3>
                  <small>{site.city} · {site.land_location || site.region_code}</small>
                </div>
                <button type="button" className="text-action" aria-label={`Remove ${site.candidate_name} from comparison`}
                  onClick={() => onRemove(site.candidate_id)}>Remove</button>
              </header>
              <dl>
                <div><dt>Land availability</dt><dd>{statusBadge(site.land_availability)}</dd></div>
                <div><dt>Land area</dt><dd>{site.land_area_m2 != null ? units(site.land_area_m2) : '—'}</dd></div>
                <div><dt>Land price</dt><dd>{site.land_price_inr_sqm != null ? `${money(site.land_price_inr_sqm)} / m²` : '—'}</dd></div>
                <div><dt>Rental cost</dt><dd>{site.rental_cost_inr_sqm_month != null ? `${money(site.rental_cost_inr_sqm_month)} / m²/mo` : '—'}</dd></div>
                <div><dt>Establishment cost</dt><dd>{inrCompact(site.establishment_cost_inr)}</dd></div>
                <div><dt>Operating cost (yr)</dt><dd>{inrCompact(site.operating_cost_inr)}</dd></div>
                <div><dt>Cost score</dt><dd>{site.cost_score != null ? `${site.cost_score}/100` : '—'}</dd></div>
                <div><dt>Suitability score</dt><dd>{site.suitability_score != null ? `${site.suitability_score}/100` : '—'}</dd></div>
                <div><dt>Evaluation status</dt><dd>{statusBadge(site.evaluation_status)}</dd></div>
              </dl>
            </article>
          ))}
        </div>
      )}
    </section>
  )
}

function CostCharts({ sites }) {
  const chartRows = sites.slice(0, 8).map(s => ({
    name: s.candidate_name.length > 13 ? s.candidate_name.slice(0, 12) + '…' : s.candidate_name,
    land: s.land_price_inr_sqm ?? 0,
    rental: s.rental_cost_inr_sqm_month ?? 0,
    establishment: s.establishment_cost_inr ?? 0,
    operating: s.operating_cost_inr ?? 0,
  }))
  const hasCosts = sites.some(s => s.land_price_inr_sqm != null)

  const charts = [
    ['Land cost comparison', 'Land price per m² (INR ₹)', 'land', 'Land price (₹/m²)', '#008268'],
    ['Rental cost comparison', 'Monthly lease rate per m² (INR ₹)', 'rental', 'Rental cost (₹/m²/mo)', '#0878bc'],
    ['Establishment cost', 'Estimated CapEx including land & fit-out (INR ₹)', 'establishment', 'Establishment cost (₹)', '#0d4f8b'],
    ['Operating cost comparison', 'Estimated annual operating cost (INR ₹)', 'operating', 'Annual operating cost (₹)', '#159947'],
  ]

  return (
    <div className="ce-charts">
      {charts.map(([title, subtitle, dataKey, label, fill]) => (
        <section className="surface padded" aria-label={title} key={dataKey}>
          <div className="surface-head" style={{ padding: '0 0 12px' }}>
            <div>
              <h2>{title}</h2>
              <p className="muted" style={{ margin: '3px 0 0' }}>{subtitle}</p>
            </div>
          </div>
          {hasCosts ? (
            <ResponsiveContainer width="100%" minWidth={0} height={220}>
              <BarChart data={chartRows} margin={{ left: 6, right: 16, top: 16, bottom: 6 }}>
                <CartesianGrid strokeDasharray="3 5" vertical={false} stroke="#dce7eb" />
                <XAxis dataKey="name" tick={{ fill: '#50647a', fontSize: 11 }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fill: '#50647a', fontSize: 11 }} axisLine={false} tickLine={false} tickFormatter={inrAxis} width={64} />
                <Tooltip formatter={val => inrCompact(val)} />
                <Bar dataKey={dataKey} name={label} fill={fill} radius={[5, 5, 0, 0]} maxBarSize={36} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <p className="muted" style={{ margin: 0 }}>Cost chart appears once Land and Rental Cost Data matches candidate cities.</p>
          )}
        </section>
      ))}
    </div>
  )
}

function ComparisonTable({ sites, selectedId, compareIds, onSelect, onToggleCompare }) {
  const [query, setQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [sort, setSort] = useState('suitability_score')
  const [asc, setAsc] = useState(false)
  const [page, setPage] = useState(0)

  const columns = [
    ['candidate_name', 'Candidate location'],
    ['land_price_inr_sqm', 'Land price'],
    ['rental_cost_inr_sqm_month', 'Rental cost'],
    ['establishment_cost_inr', 'Estimated establishment cost'],
    ['operating_cost_inr', 'Estimated operating cost'],
    ['suitability_score', 'Suitability score'],
    ['evaluation_status', 'Evaluation status'],
  ]

  const filtered = sites.filter(s => {
    if (statusFilter && s.evaluation_status !== statusFilter) return false
    const q = query.trim().toLowerCase()
    if (!q) return true
    return [s.candidate_name, s.city, s.land_location, s.site_code, s.evaluation_status]
      .filter(Boolean).join(' ').toLowerCase().includes(q)
  })

  filtered.sort((a, b) => {
    const av = a[sort]
    const bv = b[sort]
    if (av == null || bv == null) return Number(av == null) - Number(bv == null)
    const delta = typeof av === 'string' ? av.localeCompare(bv, 'en-IN') : av - bv
    return asc ? delta : -delta
  })

  function toggleSort(key) {
    setPage(0)
    setAsc(key === sort ? !asc : ['candidate_name', 'evaluation_status'].includes(key))
    setSort(key)
  }

  const safePage = page * 10 >= filtered.length ? 0 : page
  const start = safePage * 10
  const pageRows = filtered.slice(start, start + 10)
  const statuses = [...new Set([...sites.map(s => s.evaluation_status), ...(statusFilter ? [statusFilter] : [])])]

  return (
    <section className="surface records ce-table" aria-label="Cost comparison">
      <div className="surface-head">
        <div>
          <h2>Cost &amp; suitability comparison</h2>
          <p className="muted" style={{ margin: '3px 0 0' }}>
            {filtered.length} of {sites.length} candidate locations · Currency: INR (₹) · Select checkboxes to compare side by side
          </p>
        </div>
        <div className="filters">
          <label><Search size={16} />
            <input type="search" aria-label="Search cost comparison" placeholder="Candidate, city or parcel"
              value={query} onChange={e => { setQuery(e.target.value); setPage(0) }} />
          </label>
          <select aria-label="Filter by evaluation status" value={statusFilter}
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
                <th><CheckSquare size={14} style={{ display: 'inline', verticalAlign: '-2px' }} /> Compare</th>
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
              {pageRows.map(site => {
                const checked = compareIds.includes(site.candidate_id)
                return (
                  <tr key={site.candidate_id} className={site.candidate_id === selectedId ? 'ce-active' : ''}>
                    <td data-label="Compare">
                      <label className="ce-check">
                        <input type="checkbox" checked={checked}
                          aria-label={`Compare ${site.candidate_name}`}
                          onChange={() => onToggleCompare(site.candidate_id)} />
                      </label>
                    </td>
                    <td data-label="Candidate location">
                      <button type="button" className="text-action" aria-pressed={site.candidate_id === selectedId}
                        onClick={() => onSelect(site.candidate_id)}>
                        <MapPin size={14} style={{ display: 'inline', marginRight: 5 }} />
                        {site.candidate_name}
                        <small>{site.city} · {site.land_availability}{site.land_area_m2 != null ? ` (${number(site.land_area_m2)} m²)` : ''}</small>
                      </button>
                    </td>
                    <td data-label="Land price">
                      {site.land_price_inr_sqm != null ? `${money(site.land_price_inr_sqm)} / m²` : '—'}
                    </td>
                    <td data-label="Rental cost">
                      {site.rental_cost_inr_sqm_month != null
                        ? <>{money(site.rental_cost_inr_sqm_month)} / m²<small>{inrCompact(site.monthly_rental_cost_inr)} / mo</small></>
                        : '—'}
                    </td>
                    <td data-label="Estimated establishment cost">{inrCompact(site.establishment_cost_inr)}</td>
                    <td data-label="Estimated operating cost">{inrCompact(site.operating_cost_inr)}</td>
                    <td data-label="Suitability score">
                      {site.suitability_score == null ? 'Unscored' : (
                        <div className="pa-score-bar">
                          <meter min="0" max="100" value={site.suitability_score} aria-label={site.candidate_name + ' suitability score'} />
                          <b>{site.suitability_score}/100</b>
                        </div>
                      )}
                    </td>
                    <td data-label="Evaluation status">{statusBadge(site.evaluation_status)}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="padded muted">{sites.length ? 'No matching candidate locations.' : 'No candidate locations or land parcels found. Add records in Geographic Data or Land and Rental Cost Data.'}</p>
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

export default function CostEvaluation() {
  const { href } = useWorkspace()
  const [targetAreaM2, setTargetAreaM2] = useState(5000)
  const [reloadTick, setReloadTick] = useState(0)
  const [state, setState] = useState({ loading: true, view: null, error: false })
  const [selectedId, setSelectedId] = useState(null)
  const [compareIds, setCompareIds] = useState(null)

  useEffect(() => {
    const controller = new AbortController()
    loadCostEvaluation(targetAreaM2, controller.signal)
      .then(view => {
        if (controller.signal.aborted) return
        setState({ loading: false, view, error: false })
        setSelectedId(prev => view.sites.some(s => s.candidate_id === prev) ? prev : (view.sites[0]?.candidate_id ?? null))
        setCompareIds(prev => {
          if (prev === null) return view.sites.slice(0, 2).map(s => s.candidate_id)
          return prev.filter(id => view.sites.some(s => s.candidate_id === id))
        })
      })
      .catch(() => {
        if (!controller.signal.aborted) setState({ loading: false, view: null, error: true })
      })
    return () => controller.abort()
  }, [targetAreaM2, reloadTick])

  const retry = () => setReloadTick(t => t + 1)
  const activeCompareIds = compareIds ?? []
  const toggleCompare = id => {
    setCompareIds(prev => {
      const current = prev ?? []
      return current.includes(id) ? current.filter(item => item !== id) : [...current, id]
    })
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
            <span aria-current="page">Cost &amp; Location Evaluation</span>
          </nav>
          <h1>Cost &amp; Location Evaluation</h1>
          <p>Land acquisition, lease OpEx, establishment cost, and agent suitability scoring in INR (₹)</p>
        </div>
        <div className="inline-actions">
          <Link className="text-action" to={href('data-land')}>Land &amp; rental data</Link>
          <Link className="text-action" to={href('data-geographic')}>Candidate sites</Link>
          <button type="button" className="wh-refresh" aria-label="Refresh cost evaluation" disabled={loading} onClick={retry}>
            <RefreshCw size={17} />
          </button>
        </div>
      </div>

      <div className="ce-controls">
        <div>
          <b>Cost &amp; Location Evaluation Agent</b>
          <div style={{ fontSize: 12, marginTop: 2 }}>
            {view?.reason || 'Evaluates CapEx, annual operating costs, land availability, and multi-factor location suitability via FastAPI.'}
          </div>
        </div>
        <label>
          Target warehouse area
          <select aria-label="Target warehouse area" value={targetAreaM2}
            onChange={e => setTargetAreaM2(Number(e.target.value))}>
            {AREA_OPTIONS.map(area => <option key={area} value={area}>{units(area)}</option>)}
          </select>
        </label>
      </div>

      {error ? (
        <div className="surface padded" role="alert">
          Could not load cost evaluation from FastAPI. <button type="button" className="text-action" onClick={retry}>Retry</button>
        </div>
      ) : loading || !view ? (
        <p role="status">Loading cost evaluation…</p>
      ) : (
        <>
          <Stats view={view} />
          <div className="ce-grid">
            <SideBySideComparison sites={view.sites} compareIds={activeCompareIds}
              onRemove={toggleCompare} onClear={() => setCompareIds([])} />
            <LocationEvaluation site={selectedSite} targetAreaM2={view.target_area_m2} />
          </div>
          <CostCharts sites={view.sites} />
          <ComparisonTable sites={view.sites} selectedId={selectedSite?.candidate_id}
            compareIds={activeCompareIds} onSelect={setSelectedId} onToggleCompare={toggleCompare} />
        </>
      )}
    </>
  )
}
