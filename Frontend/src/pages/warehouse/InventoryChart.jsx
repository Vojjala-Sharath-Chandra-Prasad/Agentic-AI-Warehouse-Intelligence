import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useWorkspace } from '../../context/workspace'
import { whInventoryPath } from '../../routes/portals'
import { number } from '../../utils/format'

export default function InventoryChart() {
  const { data } = useWorkspace()
  const [period, setPeriod] = useState('7')
  const balances = period === 'stock'
  const days = data.movement.slice(-Number(period)).map(row => ({
    ...row, label: new Date(row.date).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', timeZone: 'UTC' }),
  }))
  const stock = data.facilities.map(site => ({
    label: site.name,
    units: data.inventory.reduce((n, item) => n + (item.facility_id === site.id ? item.quantity : 0), 0),
  }))

  const healthyCount = data.inventory.filter(item => item.quantity > (item.reorder ?? 0)).length
  const lowCount = data.inventory.filter(item => item.quantity > 0 && item.quantity <= (item.reorder ?? 0)).length
  const outCount = data.inventory.filter(item => item.quantity === 0).length

  const total = key => number(days.reduce((n, day) => n + day[key], 0))
  const axes = <>
    <CartesianGrid strokeDasharray="3 4" vertical={false} stroke="var(--chart-grid)" />
    <XAxis dataKey="label" tickLine={false} tickMargin={9} axisLine={false} minTickGap={14}
      tick={{ fill: 'var(--chart-tick)', fontSize: 11 }}
      tickFormatter={value => value.length > 14 ? value.slice(0, 12) + '…' : value} />
    <YAxis axisLine={false} tickLine={false} allowDecimals={false} width={48}
      tick={{ fill: 'var(--chart-tick)', fontSize: 11 }} />
    <Tooltip contentStyle={{
      borderRadius: 10,
      backgroundColor: 'var(--tooltip-bg)',
      borderColor: 'var(--tooltip-border)',
      color: 'var(--ink)',
      fontSize: 12,
    }} />
  </>
  return <section className="surface wh-chart">
    <div className="surface-head"><h2>{balances ? 'Inventory by Warehouse' : 'Inventory Movement'}</h2>
      <select aria-label="Chart period" value={period} onChange={e => setPeriod(e.target.value)}>
        <option value="7">Last 7 days</option><option value="14">Last 14 days</option><option value="stock">Current stock</option>
      </select>
    </div>
    {balances ? <div className="legend"><span>Units on hand</span></div>
      : <div className="legend"><span>Inbound <b>{total('inbound')}</b></span><span>Outbound <b>{total('outbound')}</b></span></div>}
    <ResponsiveContainer width="100%" height={204} minWidth={0}>
      {balances ? <BarChart data={stock} margin={{ right: 20, bottom: 8 }}>{axes}
        <Bar dataKey="units" name="Units" fill="#059669" radius={[5, 5, 0, 0]} maxBarSize={52} isAnimationActive={false} />
      </BarChart> : <AreaChart data={days} margin={{ right: 20, bottom: 8, top: 8 }}>
        {axes}
        <Area type="monotone" dataKey="inbound" name="Inbound" stroke="#059669" fill="#059669" fillOpacity={0.12} strokeWidth={2.5} isAnimationActive={false} />
        <Area type="monotone" dataKey="outbound" name="Outbound" stroke="#0284c7" fill="none" strokeWidth={2} strokeDasharray="5 4" isAnimationActive={false} />
      </AreaChart>}
    </ResponsiveContainer>
    <div className="wh-health-strip">
      <div className="wh-health-pills" aria-label="Stock health summary">
        <span className="wh-health-chip ok"><i /> {healthyCount} Healthy</span>
        <span className="wh-health-chip warn"><i /> {lowCount} Low stock</span>
        <span className="wh-health-chip bad"><i /> {outCount} Out of stock</span>
      </div>
      <Link className="text-action" to={whInventoryPath}>Inventory Hub →</Link>
    </div>
  </section>
}
