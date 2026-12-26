import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { ArrowRight, ChevronRight, ClipboardList, MapPin, Package, RefreshCw, Search, TrendingUp } from 'lucide-react'
import { useWorkspace } from '../../context/workspace'
import { demandPath } from '../../routes/portals'
import { loadDemand } from '../../services/demand'
import { number } from '../../utils/format'
import { BreakdownChart, Timeline } from './DemandCharts'
import './warehouse.css'
import './demand.css'

const periods = { '7d': '7 days', '30d': '30 days', '90d': '90 days', '6m': '6 months', '1y': '1 year' }
const horizons = ['7', '30', '90']
const formatDate = new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' })
const date = value => formatDate.format(new Date(value))
const units = value => value == null ? '—' : number(value)
const range = (from, to) => date(from) + ' – ' + date(to)
const badge = value => value ? <span className={'badge ' +
  (['High', 'Rising', 'Ready'].includes(value) ? 'good' : ['Low', 'Falling', 'Insufficient history'].includes(value) ? 'warn' : 'info')}>{value}</span> : '—'

function Stats({ report }) {
  const { highest, frequent, predicted, horizon } = report
  const values = [
    [ClipboardList, 'Total historical orders', number(report.orders), number(report.quantity) + ' units ordered'],
    [TrendingUp, 'Predicted demand', units(predicted), predicted == null ? 'Insufficient history' : 'Units over ' + horizon + ' days'],
    [MapPin, 'Highest demand region', highest?.name ?? '—', highest &&
      (predicted == null ? units(highest.quantity) + ' historical units' : units(highest.predicted) + ' predicted units')],
    [Package, 'Most frequently ordered product', frequent?.name ?? '—', frequent && number(frequent.orders) + ' orders'],
  ]
  return <div className="wh-stats df-stats">
    {values.map(([Icon, title, value, note]) => <section className="surface wh-stat" key={title}>
      <div><h2>{title}</h2><span><Icon size={18} /></span></div>
      <strong>{value}</strong><small>{note}</small>
    </section>)}
  </div>
}

function DataTable({ title, columns, rows, description, search }) {
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(0)
  const filtered = query.trim() ? rows.filter(row => search.some(key =>
    row[key]?.toLowerCase().includes(query.trim().toLowerCase()))) : rows
  const start = page * 10
  return <section aria-label={title} className="surface records df-table">
    <div className="surface-head">
      <div><h2>{title}</h2><p>{description}</p></div>
      {search && <div className="filters"><label><Search size={16} />
        <input type="search" aria-label={'Search ' + title} placeholder={search.length > 1 ? 'Product or region' : 'Region'}
          value={query} onChange={e => { setPage(0); setQuery(e.target.value) }} /></label></div>}
    </div>
    <div className="scroll-table"><table>
      <thead><tr>{columns.map(([key, label]) => <th key={key}>{label}</th>)}</tr></thead>
      <tbody>{filtered.slice(start, start + 10).map((row, index) =>
        <tr key={index}>{columns.map(([key, label, format]) =>
          <td key={key} data-label={label}>{format ? format(row[key]) : row[key] ?? 'Unmatched'}</td>)}</tr>)}
      </tbody>
    </table></div>
    {!filtered.length && <p className="padded">{query ? 'No matching records.' : 'No records for this period.'}</p>}
    {filtered.length > 10 && <div className="surface-head">
      <button className="text-action" disabled={!page} onClick={() => setPage(page - 1)}>Previous</button>
      {start + 1}–{Math.min(start + 10, filtered.length)} of {filtered.length}
      <button className="text-action" disabled={start + 10 >= filtered.length} onClick={() => setPage(page + 1)}>Next</button>
    </div>}
  </section>
}

function Details({ report }) {
  const fields = [
    ['Forecast period', range(report.forecast_start, report.forecast_end)],
    ['Predicted quantity', units(report.predicted)],
    ['Previous ' + report.horizon + ' days', report.previous_quantity == null ? 'Incomplete history' : number(report.previous_quantity) + ' units'],
    ['Prediction status', badge(report.status)],
    ['Model', report.model],
    ['Training history', report.training_days + ' calendar days'],
  ]
  return <>
    <section className="surface df-model">
      <div className="surface-head"><h2>Forecast summary</h2><span>Quantities in units</span></div>
      <dl>{fields.map(([title, value]) => <div key={title}><dt>{title}</dt><dd>{value}</dd></div>)}</dl>
      <p>For each product and delivery region, the model averages ordered units on matching weekdays within the selected history. Days without orders count as zero from the first recorded order. The forecast repeats that weekly pattern.</p>
      <p>{report.interval ? 'The shaded daily range uses the ' + report.interval +
        '. It describes past errors and does not guarantee future coverage.' :
        'Daily ranges require a forecast and at least 20 historical backtest errors.'}</p>
    </section>
    <Timeline report={report} type="forecast" />
    {report.future.length > 0 && <DataTable title="Daily forecast" rows={report.future} description="Projected units per date"
      columns={[[ 'date', 'Date', date ], ['predicted', 'Predicted units', units],
        ...(report.interval ? [['lower', 'Lower bound', units], ['upper', 'Upper bound', units]] : [])]} />}
    <Timeline report={report} type="backtest" />
    <DataTable title="Historical comparison" rows={report.history} description="A dash means no earlier matching weekday was available."
      columns={[['date', 'Date', date], ['actual', 'Actual units', units], ['predicted', 'Backtest units', units]]} />
  </>
}

function Dashboard({ report }) {
  return <>
    <Stats report={report} />
    <div className="df-grid">
      <Timeline report={report} type="history" />
      <Timeline report={report} type="forecast" />
    </div>
    <Timeline report={report} type="backtest" />
    <div className="df-grid">
      <BreakdownChart rows={report.products} report={report} />
      <BreakdownChart rows={report.regions} regional report={report} />
    </div>
    <DataTable title="Product demand by region" rows={report.rows} search={['product', 'region', 'category']}
      description="Trend compares the most recent half of the history with the preceding equal number of days."
      columns={[['product', 'Product name'], ['category', 'Category'], ['quantity', 'Historical units', units],
        ['predicted', 'Predicted units', units], ['trend', 'Trend', badge], ['region', 'Region']]} />
    <DataTable title="Regional demand" rows={report.regions} search={['name']}
      description="Scores compare predicted units with the leading region. High ≥ 70 · Moderate ≥ 35 · Low < 35."
      columns={[['name', 'Region'], ['orders', 'Total orders', units], ['predicted', 'Predicted units', units],
        ['score', 'Demand score', units], ['category', 'Demand category', badge]]} />
  </>
}

function Results({ period, horizon, details, retry }) {
  const [report, setReport] = useState(null)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    loadDemand(period, horizon, controller.signal).then(data => {
      if (!controller.signal.aborted) setReport(data)
    }).catch(() => {
      if (!controller.signal.aborted) setFailed(true)
    })
    return () => controller.abort()
  }, [period, horizon])
  if (failed) return <div role="alert" className="surface padded">Could not load the demand forecast. <button className="text-action" onClick={retry}>Retry</button></div>
  if (!report) return <p role="status">Loading demand forecast…</p>
  return <>
    <div className="df-dates">
      <span><b>History</b> {range(report.start, report.end)}</span>
      <span><b>Forecast</b> {range(report.forecast_start, report.forecast_end)}</span>
      {badge(report.status)}
    </div>
    {report.reason && <div role="status" className="df-message">{report.reason}</div>}
    {details ? <Details report={report} /> : <Dashboard report={report} />}
  </>
}

export default function DemandForecast({ details = false }) {
  const { href } = useWorkspace()
  const [params, setParams] = useSearchParams()
  const period = Object.hasOwn(periods, params.get('period')) ? params.get('period') : '30d'
  const horizon = horizons.includes(params.get('horizon')) ? params.get('horizon') : '7'
  const query = '?' + new URLSearchParams({ period, horizon })
  const [request, setRequest] = useState(0)
  const retry = () => setRequest(value => value + 1)
  const title = details ? 'Forecast details' : 'Demand Forecasting'
  return <>
    <div className="page-heading">
      <div>
        <nav aria-label="Breadcrumb" className="breadcrumbs">
          <Link to={href()}>Warehouse dashboard</Link><ChevronRight size={14} />
          {details && <><Link to={demandPath + query}>Demand Forecasting</Link><ChevronRight size={14} /></>}
          <span aria-current="page">{title}</span>
        </nav>
        <h1>{title}</h1>
        <p>Order dates in IST · Regions use delivery locations · Cancelled and future orders excluded</p>
      </div>
      <div className="inline-actions">
        <Link className="primary" to={demandPath + (details ? '' : '/details') + query}>
          {details ? 'Demand dashboard' : 'Forecast details'}<ArrowRight size={16} />
        </Link>
      </div>
    </div>
    <div className="surface df-controls">
      <div role="group" aria-label="History period">
        {Object.entries(periods).map(([id, name]) => <button key={id} aria-pressed={id === period}
          onClick={() => setParams({ period: id, horizon })}>{name}</button>)}
      </div>
      <div>
        <label>Forecast<select aria-label="Forecast horizon" value={horizon}
          onChange={e => setParams({ period, horizon: e.target.value })}>
          {horizons.map(days => <option key={days} value={days}>{days} days</option>)}
        </select></label>
        <button className="wh-refresh" aria-label="Refresh demand" onClick={retry}><RefreshCw size={17} /></button>
      </div>
    </div>
    <Results key={query + '-' + request} period={period} horizon={horizon} details={details} retry={retry} />
  </>
}
