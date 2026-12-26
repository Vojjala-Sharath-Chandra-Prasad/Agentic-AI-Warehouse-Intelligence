import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Activity, ChevronRight, History, Layers, MapPinned, RefreshCw, TrendingUp, Users } from 'lucide-react'
import { useWorkspace } from '../../context/workspace'
import { loadPopulation, runPopulation } from '../../services/population'
import { number } from '../../utils/format'
import PopulationComparison from './PopulationComparison'
import PopulationMap from './PopulationMap'
import './warehouse.css'
import './population.css'

const timestamp = new Intl.DateTimeFormat('en-IN', {
  day: 'numeric', month: 'short', year: 'numeric', hour: 'numeric', minute: '2-digit', timeZone: 'Asia/Kolkata',
})
function time(value) {
  return typeof value === 'string' && Number.isFinite(Date.parse(value))
    ? timestamp.format(new Date(value)) + ' IST' : 'Unavailable'
}

function Stats({ view, highest }) {
  const { population, analysis } = view
  const people = population.reduce((total, p) => total + p.population, 0)
  const density = population.reduce((total, p) => total + p.density_per_km2, 0)
  const count = population.length
  const items = [
    [Users, 'Total population', number(people), analysis.current && !analysis.errors.length ? 'Population analyzed' : 'Across uploaded regions'],
    [Layers, 'Number of regions', number(count), 'Distinct population records'],
    [TrendingUp, 'Highest population', highest?.area_name ?? '—', highest && number(highest.population) + ' people'],
    [MapPinned, 'Average density', count ? number(Math.round(density / count)) : '—', 'People per km² · regional mean'],
  ]
  return <div className="wh-stats pa-stats">{items.map(([Icon, label, value, note]) =>
    <section className="surface wh-stat" key={label}>
      <div><h2>{label}</h2><span><Icon size={19} /></span></div>
      <strong>{value}</strong><small>{note}</small>
    </section>)}</div>
}

function ScorePanel({ region, analysis, running }) {
  const score = region?.score
  const site = analysis.sites.find(item => item.candidate_id === region?.site?.id)
  return <aside className="surface pa-details">
    <div className="pa-score" aria-live="polite">
      <h2>Population score</h2>
      <div>
        <div className="pa-gauge" role="img" aria-label={score == null ? 'Score unavailable' : 'Score ' + score + ' out of 100'}>
          <svg viewBox="0 0 100 100" aria-hidden="true">
            <circle cx="50" cy="50" r="43" stroke="#ffffff24" />
            {score != null && <circle cx="50" cy="50" r="43" pathLength="100" stroke="#8be04f" strokeDasharray={score + ' 100'} />}
          </svg>
          <strong>{score ?? '—'}</strong><small>out of 100</small>
        </div>
        {region ? <div><b>{region.site?.region_name || region.area_name}</b>
          {site && <p>{number(site.covered_population)} people covered</p>}
          <p>{region.site ? region.area_name : region.city}</p>
          <p>{number(region.population)} residents · {number(region.density_per_km2)}/km²</p>
        </div> : <p>Select a population circle or a region in the table.</p>}
      </div>
    </div>
    <section className="pa-agent">
      <h2><Activity size={17} />Agent status</h2>
      <dl>
        <dt>Population agent</dt><dd>{analysis?.status ?? 'Unavailable'}</dd>
        <dt>Processing</dt><dd>{running ? 'Running…' : analysis.processing_status}</dd>
        <dt>Analyzed regions</dt><dd>{analysis ? number(analysis.analyzed_regions) : '—'}</dd>
        <dt>Last analysis</dt><dd>{time(analysis?.last_analysis_at)}</dd>
        <dt>Analysis errors</dt><dd>{analysis ? analysis.errors.length : '—'}</dd>
      </dl>
      {analysis?.errors.map((error, i) => <p key={i} role="alert">{error}</p>)}
    </section>
  </aside>
}

function CandidateScores({ sites, radius }) {
  if (!sites.length) return null
  return <section className="surface records pa-sites" aria-label="Candidate coverage">
    <div className="surface-head"><h2>Candidate coverage · {radius} km</h2><span>Sites can cover the same regions</span></div>
    <div className="scroll-table"><table>
      <thead><tr><th>Candidate</th><th>H3 cell</th><th>Regions</th><th>People covered</th><th>Score / 100</th></tr></thead>
      <tbody>{sites.map(site => <tr key={site.candidate_id}>
        <td data-label="Candidate">{site.candidate.region_name}</td>
        <td data-label="H3 cell">{site.h3_cell}</td>
        <td data-label="Regions">{number(site.region_ids.length)}</td>
        <td data-label="People covered">{site.covered_population == null ? 'No data' : number(site.covered_population)}</td>
        <td data-label="Score / 100"><b>{site.population_score ?? 'Unscored'}</b></td>
      </tr>)}</tbody>
    </table></div>
  </section>
}

function Results({ view, running }) {
  const [closePopupKey, setClosePopupKey] = useState(0)
  const { population, rows, analysis } = view
  const highest = population.reduce((top, area) => !top || area.population > top.population ? area : top, null)
  const [selected, choose] = useState(() => rows.find(row => row.id === highest?.id && row.score != null) ?? rows.find(row => row.score != null) ?? rows[0])
  const peak = highest?.population
  return <>
    <Stats view={view} highest={highest} />
    <div className="pa-grid">
      <PopulationMap closePopupKey={closePopupKey} view={view} selected={selected} choose={choose} peak={peak} />
      <ScorePanel region={selected} analysis={analysis} running={running} />
    </div>
    <CandidateScores sites={view.sites} radius={analysis.radius_km} />
    <PopulationComparison rows={rows} selected={selected} peak={peak} choose={row => {
      setClosePopupKey(v => v + 1)
      choose(row)
    }} />
    <section className="surface pa-history">
      <div className="surface-head"><h2><History size={18} />Analysis history</h2>
        <span>Last 20 runs</span>
      </div>
      {analysis?.history.length ? analysis.history.map((run, i) => <div className="pa-run" key={i}>
        <time>{time(run.analyzed_at)}</time><span>{run.radius_km} km · H3 res. {run.resolution}</span><span>{number(run.region_count)} regions</span>
        <span className="badge info">{run.status}</span>
      </div>) : <p className="muted">No analysis runs recorded.</p>}
    </section>
  </>
}

export default function PopulationAnalysis() {
  const { href } = useWorkspace()
  const [request, refresh] = useState(0)
  const [state, setState] = useState({})
  const [running, setRunning] = useState(false)
  const [problem, setProblem] = useState('')
  async function analyze(event) {
    event.preventDefault()
    if (running) return
    const radius = Number(event.currentTarget.elements.radius.value)
    setRunning(true)
    setProblem('')
    try {
      const result = await runPopulation(radius, state.view.analysis.source_revision)
      setState({ view: result })
    } catch (error) {
      if (error.response?.status === 409) {
        reload()
        setProblem('Data changed. Check the refreshed records before running again.')
      } else {
        const message = error.response?.data?.detail
        setProblem(typeof message === 'string' ? message : 'Could not confirm this run. Refresh to check the saved history.')
      }
    } finally {
      setRunning(false)
    }
  }
  useEffect(() => {
    const controller = new AbortController()
    loadPopulation(controller.signal).then(view => {
      if (!controller.signal.aborted) {
        setState({ view })
      }
    }).catch(() => {
      if (!controller.signal.aborted) setState({ error: true })
    })
    return () => controller.abort()
  }, [request])
  const { view, error } = state
  function reload() {
    setProblem('')
    setState({})
    refresh(request + 1)
  }
  return <>
    <div className="page-heading">
      <div>
        <nav className="breadcrumbs" aria-label="Breadcrumb">
          <Link to={href()}>Warehouse dashboard</Link><ChevronRight size={14} />
          <Link to={href('planning')}>Location Planning</Link><ChevronRight size={14} />
          <span aria-current="page">Population</span>
        </nav>
        <h1>Population Analysis</h1>
      </div>
      <div className="inline-actions">
        <button className="wh-refresh" aria-label="Refresh population" disabled={running || (!view && !error)} onClick={reload}><RefreshCw size={17} /></button>
      </div>
    </div>
    {error ? <div className="surface padded" role="alert">Could not load population analysis. <button className="text-action" onClick={reload}>Retry</button></div>
      : !view ? <p role="status">Loading population analysis…</p>
      : <>
        <div className="pa-mode">
          <div>
            <b>Workspace data · H3 resolution {view.analysis.resolution}</b>
            <p>{!view.population.length || !view.candidates.length
              ? 'Add population records and candidate locations to run the analysis.'
              : view.analysis.processing_status === 'Inputs changed' ? 'Inputs changed. Run again to update scores.'
              : view.analysis.current ? view.analysis.processing_status + ' · Last radius ' + view.analysis.radius_km + ' km'
              : 'Choose a coverage radius for all candidate sites.'}</p>
            <Link className="text-action" to={href('data-geographic')}>Manage candidate locations</Link>
          </div>
          <form className="pa-controls" onSubmit={analyze}>
            <label>Radius (km)<input name="radius" type="number" min="1" max="200" step="1"
              defaultValue={view.analysis.radius_km} required disabled={running} /></label>
            <button className="primary" disabled={running || !view.population.length || !view.candidates.length}>
              {running ? 'Analyzing…' : 'Run analysis'}
            </button>
          </form>
          <details><summary>How population scores work</summary>
            <p>The agent groups uploaded regions into H3 cells using their coordinates. Each site scores the percentage of all uploaded residents in cells whose centres fall within its straight-line radius. A score of 75 means 75% coverage. Sites with no measured cells stay unscored.</p>
            <p>Use distinct, non-overlapping population records. Cell centres approximate coverage. This measure ignores road travel and polygon boundaries.</p>
          </details>
        </div>
        {problem && <p className="auth-error" role="alert">{problem}</p>}
        <Results key={view.analysis.history[0]?.id ?? 'new'} view={view} running={running} />
      </>}
  </>
}
