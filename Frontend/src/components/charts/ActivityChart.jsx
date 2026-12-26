import { useState } from 'react'
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { movement } from '../../preview/records'
import { useWorkspace } from '../../context/workspace'

function requestHistory(plans, days) {
  const today = new Date().toLocaleDateString('sv-SE', { timeZone: 'Asia/Kolkata' })
  return Array.from({ length: days }, (_, i) => {
    const day = new Date(today)
    day.setUTCDate(day.getUTCDate() - days + i + 1)
    const submitted = plans.filter(p => p.date === day.toISOString().slice(0, 10))
    return {
      date: day.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' }),
      Submitted: submitted.length,
      'Now approved': submitted.filter(p => p.status === 'Approved').length,
    }
  })
}

export default function ActivityChart() {
  const { role, data: records } = useWorkspace()
  const [days, setDays] = useState(7)
  const [title, primary, secondary, x, y] = movement[role] || ['Requests by submission date', 'Submitted', 'Now approved']
  const data = role === 'company' ? requestHistory(records.plans, days) : x.map((value, index) => ({ date: (index + 3) + ' Dec', [primary]: value, [secondary]: y[index] })).slice(-days)
  return (
    <section className="surface activity-chart">
      <div className="surface-head">
        <h2>{title}</h2>
        <select aria-label="Chart period" value={days} onChange={e => setDays(Number(e.target.value))}>
          <option value={7}>7 days</option><option value={14}>14 days</option>
        </select>
      </div>
      <div className="legend"><span>{primary}</span><span>{secondary}</span></div>
      <ResponsiveContainer width="100%" height={230} minWidth={0}>
        <AreaChart data={data} margin={{ left: -20, right: 20, top: 12, bottom: 4 }}>
          <CartesianGrid strokeDasharray="3 4" vertical={false} stroke="var(--chart-grid)" />
          <XAxis dataKey="date" tickLine={false} tickMargin={8} axisLine={false} minTickGap={12}
            tick={{ fill: 'var(--chart-tick)', fontSize: 11 }} />
          <YAxis allowDecimals={false} axisLine={false} tickLine={false}
            tick={{ fill: 'var(--chart-tick)', fontSize: 11 }} />
          <Tooltip contentStyle={{
            borderRadius: 10,
            backgroundColor: 'var(--tooltip-bg)',
            borderColor: 'var(--tooltip-border)',
            color: 'var(--ink)',
            fontSize: 12,
          }} />
          <Area type="monotone" dataKey={primary} stroke="#059669" fill="#059669" fillOpacity={0.12} strokeWidth={2.5} isAnimationActive={false} />
          <Area type="monotone" dataKey={secondary} stroke="#0284c7" fill="none" strokeWidth={2} strokeDasharray="5 4" isAnimationActive={false} />
        </AreaChart>
      </ResponsiveContainer>
    </section>
  )
}
