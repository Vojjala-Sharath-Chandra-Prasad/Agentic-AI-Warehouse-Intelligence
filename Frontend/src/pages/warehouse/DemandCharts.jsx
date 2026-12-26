import {
  Area, Bar, BarChart, CartesianGrid, ComposedChart, Line,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { number } from '../../utils/format'

const historical = '#008268'
const predicted = '#0878bc'
const shortDate = new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'short', timeZone: 'UTC' })
const day = value => shortDate.format(new Date(value))
const compact = new Intl.NumberFormat('en-IN', { notation: 'compact', maximumFractionDigits: 1 })
const axes = { axisLine: false, tickLine: false, tick: { fill: '#50647a', fontSize: 11 } }
const grid = <CartesianGrid strokeDasharray="3 5" vertical={false} stroke="#dce7eb" />

function Hover({ active, payload, label }) {
  if (!active || !payload?.length) return null
  return <div className="df-tooltip"><b>{label}</b>
    {payload.map(item => <p key={item.name}>{item.name} · {Array.isArray(item.value)
      ? item.value.map(number).join(' – ') : number(item.value)}</p>)}
  </div>
}

function Chart({ title, caption, legend, children, empty }) {
  return <section className="surface df-chart" aria-label={title}>
    <div className="surface-head"><div><h2>{title}</h2><p>{caption}</p></div>
      {!empty && <div className="df-legend">{legend.map(([name, color]) =>
        <span key={name}><i style={{ background: color }} />{name}</span>)}</div>}
    </div>
    {empty ? <p className="df-placeholder">{empty}</p> :
      <ResponsiveContainer width="100%" minWidth={0} height={245}>{children}</ResponsiveContainer>}
  </section>
}

export function Timeline({ report, type }) {
  const future = type === 'forecast'
  const comparison = type === 'backtest'
  const range = future && report.interval
  const rows = future ? report.future.map(row => ({ ...row, band: [row.lower, row.upper] })) : report.history
  const legend = []
  if (!future) legend.push(['Actual', historical])
  if (future || comparison) legend.push([comparison ? 'Backtest' : 'Forecast', predicted])
  if (range) legend.push(['Error band', '#96d9fa'])
  const title = future ? 'Predicted demand' : comparison ? 'Actual versus predicted' : 'Historical demand'
  const caption = future ? 'Units per day · next ' + report.horizon + ' days'
    : comparison ? 'One-day backtest using earlier orders only' : 'Ordered units per day'
  const observations = rows.filter(row => row.predicted != null).length
  const noComparison = comparison && observations === 0
  return <Chart title={title} caption={caption} legend={legend}
    empty={!rows.length ? report.reason : noComparison ? 'A previous matching weekday is needed to compare predictions.' : null}>
    <ComposedChart data={rows} margin={{ right: 24, bottom: 10, top: 8 }}>
      {grid}
      <XAxis {...axes} dataKey="date" tickFormatter={day} minTickGap={22} tickMargin={10} />
      <YAxis {...axes} width={52} tickFormatter={compact.format} />
      <Tooltip content={<Hover />} />
      {range && <Area dataKey="band" name="Daily range" fill="#80d2ff" fillOpacity={0.36} stroke="none" isAnimationActive={false} />}
      {!future && <Line dataKey="actual" name="Actual" stroke={historical} strokeWidth={2.6}
        dot={rows.length < 15} isAnimationActive={false} />}
      {(future || comparison) && <Line dataKey="predicted" name={comparison ? 'Backtest' : 'Forecast'}
        stroke={predicted} strokeWidth={2.6} strokeDasharray={comparison ? '6 4' : undefined}
        dot={observations < 15}
        isAnimationActive={false} />}
    </ComposedChart>
  </Chart>
}

export function BreakdownChart({ rows, regional, report }) {
  const title = regional ? 'Regional demand comparison' : 'Product demand'
  const ready = report.status === 'Ready'
  const legend = [['Historical · ' + report.training_days + ' days', historical]]
  if (ready) legend.push(['Predicted · ' + report.horizon + ' days', predicted])
  return <Chart title={title} caption={(rows.length > 6 ? 'Top 6 · ' : '') +
    (regional && ready ? 'By forecast units' : 'By historical units')} legend={legend}
    empty={!rows.length && 'No orders to compare.'}>
    <BarChart layout="vertical" data={rows.slice(0, 6)} margin={{ left: 8, right: 20, bottom: 8 }}>
      <CartesianGrid horizontal={false} strokeDasharray="3 5" stroke="#dce7eb" />
      <XAxis {...axes} type="number" tickFormatter={compact.format} />
      <YAxis {...axes} type="category" dataKey="name" width={94} interval={0}
        tickFormatter={name => name.length > 13 ? name.slice(0, 12) + '…' : name} />
      <Tooltip content={<Hover />} cursor={{ fill: '#edf5f7' }} />
      <Bar dataKey="quantity" name="Historical" fill={historical} maxBarSize={14} radius={[0, 4, 4, 0]} isAnimationActive={false} />
      {ready && <Bar dataKey="predicted" name="Predicted" fill={predicted} maxBarSize={14} radius={[0, 4, 4, 0]} isAnimationActive={false} />}
    </BarChart>
  </Chart>
}
