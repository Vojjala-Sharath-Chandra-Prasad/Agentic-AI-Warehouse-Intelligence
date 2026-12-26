import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import {
  Activity, ArrowDown, ArrowUp, ArrowUpDown, Bot, CheckCircle2, ChevronRight,
  Clock, Play, Plus, RefreshCw, RotateCcw, Search, Send, Sliders, Sparkles, XCircle,
} from 'lucide-react'
import { useWorkspace } from '../../context/workspace'
import { companyApi } from '../../services/company'
import { coordinatorApi, DEFAULT_WEIGHTS } from '../../services/coordinator'
import { money, units } from '../../utils/format'
import CoordinatorMap from './CoordinatorMap'
import '../warehouse/warehouse.css'
import '../warehouse/population.css'
import '../warehouse/accessibility.css'
import './coordinator.css'

const AGENT_NAMES = [
  ['population', 'Population Analysis Agent'],
  ['demand', 'Demand Forecasting Agent'],
  ['accessibility', 'Accessibility Analysis Agent'],
  ['cost', 'Cost and Location Evaluation Agent'],
  ['coordinator', 'Coordinator Agent'],
]

const WEIGHT_FIELDS = [
  ['population', 'Population'],
  ['demand', 'Customer Demand'],
  ['accessibility', 'Accessibility'],
  ['cost', 'Cost'],
  ['land_suitability', 'Land Suitability'],
]

function pendingAgents(running = false) {
  return AGENT_NAMES.map(([key, name]) => ({
    key,
    name,
    status: running ? 'Running' : 'Pending',
    duration_ms: null,
    summary: running
      ? 'Executing LangGraph node and computing metrics via FastAPI…'
      : 'Submit or run an evaluation to execute this agent.',
    details: null,
  }))
}

function inrCompact(value) {
  if (value == null) return '—'
  if (value >= 1e7) return `₹${(value / 1e7).toFixed(2)} Cr`
  if (value >= 1e5) return `₹${(value / 1e5).toFixed(2)} L`
  return money(Math.round(value))
}

function agentBadge(status) {
  if (status === 'Completed') return <span className="badge good"><CheckCircle2 size={12} style={{ display: 'inline', marginRight: 4 }} />Completed</span>
  if (status === 'Running') return <span className="badge info"><Clock size={12} style={{ display: 'inline', marginRight: 4 }} />Running</span>
  if (status === 'Failed') return <span className="badge bad"><XCircle size={12} style={{ display: 'inline', marginRight: 4 }} />Failed</span>
  return <span className="badge warn">Pending</span>
}

function AgentStatusGrid({ statuses, busy }) {
  const list = busy ? pendingAgents(true) : (statuses?.length ? statuses : pendingAgents(false))
  const completed = list.filter(a => a.status === 'Completed').length
  return (
    <section aria-label="Agent execution dashboard">
      <div className="surface-head" style={{ padding: '0 0 10px' }}>
        <div>
          <h2>Agent execution pipeline</h2>
          <p className="muted" style={{ margin: '2px 0 0' }}>
            {completed} of {list.length} LangGraph agents completed
          </p>
        </div>
      </div>
      <div className="ca-agents">
        {list.map((agent, idx) => (
          <article className={'ca-agent-card ' + agent.status.toLowerCase()} key={agent.key}>
            <div className="ca-agent-top">
              <span>Agent {idx + 1}</span>
              {agentBadge(agent.status)}
            </div>
            <h3>{agent.name}</h3>
            <p>{agent.summary}</p>
            {agent.duration_ms != null && (
              <span className="muted" style={{ fontSize: 11 }}>{agent.duration_ms} ms</span>
            )}
          </article>
        ))}
      </div>
    </section>
  )
}

function WeightConfigurator({ weights, setWeights, onApply, activeRun, busy }) {
  const total = Object.values(weights).reduce((acc, v) => acc + (Number(v) || 0), 0)
  const valid = total === 100 && Object.values(weights).every(v => Number.isInteger(v) && v >= 0 && v <= 100)

  function update(key, raw) {
    const num = Math.max(0, Math.min(100, Math.round(Number(raw) || 0)))
    setWeights(prev => ({ ...prev, [key]: num }))
  }

  return (
    <section className="surface padded" aria-label="Weight configuration">
      <div className="surface-head" style={{ padding: '0 0 12px' }}>
        <div>
          <h2><Sliders size={16} style={{ display: 'inline', marginRight: 6 }} />Weight configuration</h2>
          <p className="muted" style={{ margin: '3px 0 0' }}>Adjust scoring weights (must total 100%)</p>
        </div>
        <span className={'badge ' + (valid ? 'good' : 'bad')}>Total: {total}%</span>
      </div>
      <div className="ca-weights">
        {WEIGHT_FIELDS.map(([key, label]) => (
          <div className="ca-weight-row" key={key}>
            <label htmlFor={'w-' + key}>{label}</label>
            <input id={'w-' + key} type="range" min="0" max="100" value={weights[key]}
              onChange={e => update(key, e.target.value)} />
            <input aria-label={`${label} weight percentage`} type="number" min="0" max="100" step="1"
              value={weights[key]} onChange={e => update(key, e.target.value)} />
          </div>
        ))}
      </div>
      {!valid && <p className="auth-error" role="alert" style={{ marginTop: 10 }}>Weights must total 100% before applying.</p>}
      <div className="inline-actions" style={{ marginTop: 14 }}>
        <button type="button" className="text-action" disabled={busy}
          onClick={() => setWeights({ ...DEFAULT_WEIGHTS })}>
          <RotateCcw size={14} /> Reset defaults
        </button>
        {activeRun && (
          <button type="button" className="primary" disabled={!valid || busy} onClick={onApply}>
            Apply weights
          </button>
        )}
      </div>
    </section>
  )
}

function RecommendationHero({ site, topSite, explanation }) {
  const fmt = val => val == null ? '—' : `${val}/100`
  const isTop = topSite && site.candidate_id === topSite.candidate_id
  return (
    <section aria-label="Final AI recommendation">
      <div className="ca-hero">
        <div className="ca-hero-head">
          <div>
            <span className="badge good" style={{ marginBottom: 8, display: 'inline-block' }}>
              {isTop ? `#${site.rank} Top Recommended Location` : `Selected Rank #${site.rank}`}
            </span>
            <h2>{site.location_name}</h2>
            <small>
              {site.city} · {site.region_code} · Land: {site.land_availability}
              {site.land_area_m2 != null ? ` (${units(site.land_area_m2)})` : ''}
            </small>
          </div>
          <div style={{ textAlign: 'right' }}>
            <div style={{ fontSize: 12, color: '#b8e5dc' }}>Overall composite score</div>
            <strong style={{ fontSize: 32, fontWeight: 800 }}>{site.overall_score}<span style={{ fontSize: 16 }}>/100</span></strong>
            <div style={{ fontSize: 12, color: '#c8ebe3', marginTop: 2 }}>
              Est. CapEx: {inrCompact(site.estimated_establishment_cost_inr)} · OpEx/yr: {inrCompact(site.estimated_operating_cost_inr)}
            </div>
          </div>
        </div>
        <div className="ca-hero-metrics">
          <div className="ca-factor-chip"><span>Population</span><strong>{fmt(site.population_score)}</strong></div>
          <div className="ca-factor-chip"><span>Customer demand</span><strong>{fmt(site.demand_score)}</strong></div>
          <div className="ca-factor-chip"><span>Accessibility</span><strong>{fmt(site.accessibility_score)}</strong></div>
          <div className="ca-factor-chip"><span>Cost efficiency</span><strong>{fmt(site.cost_score)}</strong></div>
          <div className="ca-factor-chip"><span>Land suitability</span><strong>{fmt(site.land_suitability_score)}</strong></div>
        </div>
      </div>

      <article className="surface padded" style={{ marginTop: 14 }} aria-label="AI explanation">
        <div className="surface-head" style={{ padding: '0 0 8px' }}>
          <div>
            <h2><Sparkles size={16} style={{ display: 'inline', marginRight: 6 }} />Coordinator AI explanation</h2>
            <p className="muted" style={{ margin: '2px 0 0' }}>
              {explanation.ai_powered
                ? `Generated by Gemini (${explanation.ai_model}) using computed agent scores`
                : 'Synthesized directly by Coordinator Agent from computed quantitative metrics'}
            </p>
          </div>
          <span className={'badge ' + (explanation.ai_powered ? 'good' : 'info')}>
            {explanation.ai_powered ? 'Gemini AI' : 'Agent synthesis'}
          </span>
        </div>
        <p style={{ margin: '0 0 10px', color: '#10253a', fontWeight: 600 }}>{explanation.why_recommended}</p>
        <div className="ca-explain-grid">
          <div className="ca-explain-box">
            <h3>Main advantages</h3>
            <ul>{explanation.advantages.map((item, i) => <li key={i}>{item}</li>)}</ul>
          </div>
          <div className="ca-explain-box">
            <h3>Potential limitations</h3>
            <ul>{explanation.limitations.map((item, i) => <li key={i}>{item}</li>)}</ul>
          </div>
          <div className="ca-explain-box">
            <h3>Cost considerations</h3>
            <p>{explanation.cost_considerations}</p>
          </div>
          <div className="ca-explain-box">
            <h3>Accessibility &amp; demand</h3>
            <p>{explanation.accessibility_advantages}</p>
            <p style={{ marginTop: 6 }}>{explanation.demand_potential}</p>
          </div>
        </div>
        {Array.isArray(site.nearby_logistics_parks) && site.nearby_logistics_parks.length > 0 && (
          <div className="gmap-places-box" aria-label="Nearby logistics parks from Google Places">
            <strong style={{ fontSize: 12 }}>Nearby Logistics Parks (Google Places API)</strong>
            <div className="gmap-places-list">
              {site.nearby_logistics_parks.map((park, i) => (
                <div className="gmap-place-item" key={park.place_id || i}>
                  <b>{park.name}</b>
                  <span className="muted">{park.address || 'Verified logistics hub'}</span>
                  {park.rating != null && <div style={{ marginTop: 2, fontWeight: 600 }}>Rating: {park.rating}/5</div>}
                </div>
              ))}
            </div>
          </div>
        )}
      </article>
    </section>
  )
}

function ComparisonTable({ recommendations, selectedId, onSelect }) {
  const [query, setQuery] = useState('')
  const [sort, setSort] = useState('rank')
  const [asc, setAsc] = useState(true)

  const columns = [
    ['rank', 'Rank'],
    ['location_name', 'Location'],
    ['population_score', 'Population score'],
    ['demand_score', 'Demand score'],
    ['accessibility_score', 'Accessibility score'],
    ['cost_score', 'Cost score'],
    ['land_suitability_score', 'Land suitability score'],
    ['overall_score', 'Overall score'],
  ]

  const filtered = recommendations.filter(r => {
    const q = query.trim().toLowerCase()
    if (!q) return true
    return [r.location_name, r.city, r.region_code].filter(Boolean).join(' ').toLowerCase().includes(q)
  })

  filtered.sort((a, b) => {
    const av = a[sort]
    const bv = b[sort]
    if (av == null || bv == null) return Number(av == null) - Number(bv == null)
    const delta = typeof av === 'string' ? av.localeCompare(bv, 'en-IN') : av - bv
    return asc ? delta : -delta
  })

  function toggleSort(key) {
    setAsc(key === sort ? !asc : ['rank', 'location_name'].includes(key))
    setSort(key)
  }

  return (
    <section className="surface records ca-table" aria-label="Coordinator location comparison">
      <div className="surface-head">
        <div>
          <h2>Location comparison</h2>
          <p className="muted" style={{ margin: '3px 0 0' }}>{filtered.length} of {recommendations.length} evaluated candidate locations</p>
        </div>
        <div className="filters">
          <label><Search size={16} />
            <input type="search" aria-label="Search recommended locations" placeholder="Location or city"
              value={query} onChange={e => setQuery(e.target.value)} />
          </label>
        </div>
      </div>

      {filtered.length ? (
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
              {filtered.map(site => (
                <tr key={site.candidate_id} className={site.candidate_id === selectedId ? 'ca-active' : ''}>
                  <td data-label="Rank"><b>#{site.rank}</b></td>
                  <td data-label="Location">
                    <button type="button" className="text-action" aria-pressed={site.candidate_id === selectedId}
                      onClick={() => onSelect(site.candidate_id)}>
                      {site.location_name}
                      <small>{site.city} · {site.land_availability}</small>
                    </button>
                  </td>
                  <td data-label="Population score">{site.population_score ?? '—'}</td>
                  <td data-label="Demand score">{site.demand_score ?? '—'}</td>
                  <td data-label="Accessibility score">{site.accessibility_score ?? '—'}</td>
                  <td data-label="Cost score">{site.cost_score ?? '—'}</td>
                  <td data-label="Land suitability score">{site.land_suitability_score ?? '—'}</td>
                  <td data-label="Overall score">
                    <div className="pa-score-bar">
                      <meter min="0" max="100" value={site.overall_score} aria-label={`${site.location_name} overall score`} />
                      <b>{site.overall_score}/100</b>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="padded muted">{recommendations.length ? 'No matching candidate locations.' : 'Run Coordinator Agent to evaluate locations.'}</p>
      )}
    </section>
  )
}

function InlinePlanningRequest({ providers, centres, busy, onSubmitted, onClose }) {
  const [error, setError] = useState('')
  async function handleSubmit(event) {
    event.preventDefault()
    if (busy) return
    const values = Object.fromEntries(new FormData(event.currentTarget))
    for (const k of Object.keys(values)) values[k] = values[k].trim()
    if (!values.city || !values.product_category || !values.notes || !values.transport) {
      setError('Complete region, category, business requirements, and transportation requirements.')
      return
    }
    const payload = {
      provider_id: Number(values.provider_id),
      service: 'AI location planning',
      city: values.city,
      capacity: Number(values.capacity),
      storage: values.storage,
      product_category: values.product_category,
      expected_units: Number(values.expected_units),
      preferred_budget_inr: values.preferred_budget_inr ? Number(values.preferred_budget_inr) : null,
      notes: values.notes,
      transport: values.transport,
    }
    setError('')
    await onSubmitted(payload, setError)
  }

  return (
    <section className="surface padded" aria-label="Location planning request form">
      <div className="surface-head" style={{ padding: 0 }}>
        <div>
          <h2>New Location Planning Request</h2>
          <p className="muted" style={{ margin: '3px 0 0' }}>Submit warehouse requirements and automatically launch the Coordinator Agent</p>
        </div>
        <button type="button" className="text-action" onClick={onClose}>Close</button>
      </div>
      <form className="ca-inline-form" onSubmit={handleSubmit}>
        <label>Warehouse provider
          <select name="provider_id" required defaultValue={providers[0]?.id || ''}>
            {providers.map(p => <option key={p.id} value={p.id}>{p.name} · #{p.id}</option>)}
          </select>
        </label>
        <label>Preferred geographic region
          <input name="city" required list="coord-regions" maxLength={100} placeholder="e.g. Chennai" />
          <datalist id="coord-regions">{Object.keys(centres || {}).map(c => <option key={c} value={c} />)}</datalist>
        </label>
        <label>Required warehouse capacity (m²)
          <input name="capacity" type="number" required min="1" step="0.01" placeholder="e.g. 5000" />
        </label>
        <label>Storage type
          <select name="storage" defaultValue="Ambient">
            <option>Ambient</option><option>Cold storage</option><option>Industrial</option>
          </select>
        </label>
        <label>Product category
          <input name="product_category" required maxLength={120} placeholder="e.g. Electronics" />
        </label>
        <label>Expected order volume (units)
          <input name="expected_units" type="number" required min="1" step="1" placeholder="e.g. 12000" />
        </label>
        <label className="wide">Preferred budget (INR ₹)
          <input name="preferred_budget_inr" type="number" required min="1000" step="0.01" placeholder="e.g. 150000000" />
        </label>
        <label>Business requirements
          <textarea name="notes" required rows={2} maxLength={500} placeholder="Dock hours, handling SLAs" />
        </label>
        <label>Transportation requirements
          <textarea name="transport" required rows={2} maxLength={500} placeholder="Highway corridors, fleet access" />
        </label>
        {error && <p className="auth-error wide" role="alert">{error}</p>}
        <div className="wide inline-actions" style={{ justifyContent: 'flex-end' }}>
          <button type="submit" className="primary" disabled={busy}>
            <Send size={15} /> {busy ? 'Submitting & Running Agents…' : 'Submit Location Planning Request'}
          </button>
        </div>
      </form>
    </section>
  )
}

export default function CoordinatorAnalysis() {
  const { data: workspace, href, commit, refresh } = useWorkspace()
  const [searchParams, setSearchParams] = useSearchParams()
  const reqParam = searchParams.get('request')

  const [runs, setRuns] = useState([])
  const [activeRun, setActiveRun] = useState(null)
  const [selectedId, setSelectedId] = useState(null)
  const [weights, setWeights] = useState({ ...DEFAULT_WEIGHTS })
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [showRequestForm, setShowRequestForm] = useState(false)
  const [selectedRequestId, setSelectedRequestId] = useState(reqParam || '')
  const [selectedProviderId, setSelectedProviderId] = useState('')

  const requests = workspace.plans || []
  const providers = workspace.providers || []

  useEffect(() => {
    const controller = new AbortController()
    coordinatorApi.listRuns(controller.signal)
      .then(res => {
        if (controller.signal.aborted) return
        setRuns(res.runs)
        const matchingRun = reqParam
          ? res.runs.find(r => String(r.request_id) === String(reqParam))
          : res.runs[0]
        if (matchingRun) {
          setActiveRun(matchingRun)
          setWeights({ ...matchingRun.weights })
          setSelectedId(matchingRun.recommendations[0]?.candidate_id ?? null)
        }
        setLoading(false)
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setError('Could not load Coordinator Agent runs.')
          setLoading(false)
        }
      })
    return () => controller.abort()
  }, [reqParam])

  const effectiveReqId = selectedRequestId || (requests[0] ? String(requests[0].id) : '')
  const effectiveProvId = selectedProviderId || (providers[0] ? String(providers[0].id) : '')

  async function runCoordinator(overrideReqId = null) {
    const total = Object.values(weights).reduce((a, b) => a + b, 0)
    if (total !== 100) {
      setError('Weights must total 100% before running evaluation.')
      return
    }
    setBusy(true)
    setError('')
    try {
      const rid = overrideReqId || (effectiveReqId ? Number(effectiveReqId) : null)
      const payload = rid
        ? { request_id: rid, weights }
        : { provider_id: effectiveProvId ? Number(effectiveProvId) : null, weights }
      const run = await coordinatorApi.runAnalysis(payload)
      setActiveRun(run)
      setRuns(prev => [run, ...prev.filter(r => r.id !== run.id)])
      setSelectedId(run.recommendations[0]?.candidate_id ?? null)
      await refresh()
    } catch (err) {
      setError(err.response?.data?.detail || 'Coordinator Agent execution failed.')
    } finally {
      setBusy(false)
    }
  }

  async function handleApplyWeights() {
    if (!activeRun || busy) return
    setBusy(true)
    setError('')
    try {
      const updated = await coordinatorApi.reweight(activeRun.id, weights)
      setActiveRun(updated)
      setRuns(prev => prev.map(r => r.id === updated.id ? updated : r))
      setSelectedId(updated.recommendations[0]?.candidate_id ?? null)
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not apply updated weights.')
    } finally {
      setBusy(false)
    }
  }

  async function handleInlineRequest(payload, setFormError) {
    setBusy(true)
    setError('')
    try {
      await commit(companyApi.submit(payload), 'Location planning request submitted. Running multi-agent evaluation…')
      const freshWs = (await companyApi.requests()).data
      const newestReq = freshWs.plans?.[0]
      if (newestReq) {
        setSelectedRequestId(String(newestReq.id))
        setSearchParams({ request: String(newestReq.id) })
        const run = await coordinatorApi.runAnalysis({ request_id: newestReq.id, weights })
        setActiveRun(run)
        setRuns(prev => [run, ...prev])
        setSelectedId(run.recommendations[0]?.candidate_id ?? null)
      }
      setShowRequestForm(false)
    } catch (err) {
      setFormError(err.response?.data?.detail || 'Could not submit location planning request.')
    } finally {
      setBusy(false)
    }
  }

  const recommendations = activeRun?.recommendations || []
  const topSite = recommendations[0] || null
  const activeSite = recommendations.find(r => r.candidate_id === selectedId) || topSite

  return (
    <>
      <div className="page-heading">
        <div>
          <nav aria-label="Breadcrumb" className="breadcrumbs">
            <Link to={href()}>Company dashboard</Link><ChevronRight size={14} />
            <Link to={href('planning')}>AI Location Planning</Link><ChevronRight size={14} />
            <span aria-current="page">Coordinator Agent Analysis</span>
          </nav>
          <h1><Bot size={24} style={{ display: 'inline', verticalAlign: '-4px', marginRight: 8 }} />Agent Execution &amp; AI Recommendation</h1>
          <p>LangGraph Coordinator orchestrating Population, Demand, Accessibility, and Cost Evaluation agents</p>
        </div>
        <div className="inline-actions">
          <button type="button" className="text-action" onClick={() => setShowRequestForm(v => !v)}>
            <Plus size={16} /> New planning request
          </button>
          <Link className="text-action" to={href('my-warehouses') + '?tab=requests'}>My Warehouses</Link>
          <Link className="text-action" to={href('my-warehouses') + '?tab=proposals'}>Proposals</Link>
          <Link className="text-action" to={href('nearby')}>Nearby Services</Link>
          <button type="button" className="wh-refresh" aria-label="Reload coordinator runs" disabled={busy}
            onClick={() => coordinatorApi.listRuns().then(res => setRuns(res.runs)).catch(() => {})}>
            <RefreshCw size={17} />
          </button>
        </div>
      </div>

      {showRequestForm && (
        <InlinePlanningRequest providers={providers} centres={workspace.centres} busy={busy}
          onSubmitted={handleInlineRequest} onClose={() => setShowRequestForm(false)} />
      )}

      <div className="ca-banner">
        <div>
          <b>Multi-agent evaluation control</b>
          <div style={{ fontSize: 12, marginTop: 2 }}>
            {activeRun?.request_id
              ? `Evaluated Request #${activeRun.request_id} · Provider: ${activeRun.provider_name || 'Warehouse Provider'}`
              : 'Select a submitted planning request or provider and launch the 5-agent LangGraph pipeline.'}
          </div>
        </div>
        <div className="ca-banner-actions">
          {requests.length > 0 ? (
            <select aria-label="Select planning request" value={effectiveReqId}
              onChange={e => setSelectedRequestId(e.target.value)}>
              {requests.map(r => (
                <option key={r.id} value={r.id}>
                  Request #{r.id} · {r.city} · {units(r.capacity)} ({r.status})
                </option>
              ))}
            </select>
          ) : providers.length > 0 ? (
            <select aria-label="Select warehouse provider" value={effectiveProvId}
              onChange={e => setSelectedProviderId(e.target.value)}>
              {providers.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          ) : null}
          {runs.length > 1 && (
            <select aria-label="Previous evaluation runs" value={activeRun?.id || ''}
              onChange={e => {
                const found = runs.find(r => String(r.id) === e.target.value)
                if (found) {
                  setActiveRun(found)
                  setWeights({ ...found.weights })
                  setSelectedId(found.recommendations[0]?.candidate_id ?? null)
                }
              }}>
              {runs.map(r => (
                <option key={r.id} value={r.id}>
                  Run #{r.id} · {r.summary?.top_location?.location_name || r.status}
                </option>
              ))}
            </select>
          )}
          <button type="button" className="primary" disabled={busy || (!requests.length && !providers.length)}
            onClick={() => runCoordinator()}>
            <Play size={15} /> {busy ? 'Running Agents…' : 'Run Multi-Agent Evaluation'}
          </button>
        </div>
      </div>

      {error && <div className="auth-error" role="alert">{error}</div>}

      {loading ? (
        <p role="status">Loading agent evaluation dashboard…</p>
      ) : (
        <>
          <AgentStatusGrid statuses={activeRun?.agent_statuses} busy={busy} />

          <div className="ca-main-grid">
            {activeSite ? (
              <RecommendationHero site={activeSite} topSite={topSite} explanation={activeSite.explanation} />
            ) : (
              <section className="surface padded" aria-label="Final AI recommendation">
                <h2><Activity size={17} style={{ display: 'inline', marginRight: 6 }} />No recommendations generated yet</h2>
                <p className="muted">Submit a Location Planning Request or click Run Multi-Agent Evaluation to score candidate locations across all 5 agents.</p>
              </section>
            )}
            <WeightConfigurator weights={weights} setWeights={setWeights}
              onApply={handleApplyWeights} activeRun={activeRun} busy={busy} />
          </div>

          {recommendations.length > 0 && (
            <>
              <CoordinatorMap
                recommendations={recommendations}
                selectedId={activeSite?.candidate_id}
                onSelect={setSelectedId}
                originInfo={activeRun?.summary?.maps_platform?.origin || null}
              />
              <ComparisonTable recommendations={recommendations} selectedId={activeSite?.candidate_id} onSelect={setSelectedId} />
            </>
          )}
        </>
      )}
    </>
  )
}
