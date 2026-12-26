import { useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowUpRight, ArrowRight, ClipboardList, Warehouse,
  CheckCircle2, Inbox, ChevronRight, Search, Landmark, MapPin,
} from 'lucide-react'
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts'
import { useWorkspace } from '../../context/workspace'
import { money, number, units, utilization } from '../../utils/format'
import { Badge } from '../../components/tables/Records'
import WarehouseMap from '../../components/map/WarehouseMap'
import RecordDialog from './RecordDialog'
import './warehouse.css'

const sum = (rows, key) => rows.reduce((total, row) => total + Number(row[key] || 0), 0)
const active = row => ['Submitted', 'Under review'].includes(row.status)

function utilizationRatio(used, capacity) {
  return capacity > 0 ? Math.min(100, Math.round((used / capacity) * 100)) : 0
}

function utilizationColor(pct) {
  if (pct >= 90) return '#dc2626'
  if (pct >= 75) return '#d97706'
  return '#059669'
}

function Indicators() {
  const { data: { facilities, plans, land_parcels: parcels = [] }, href } = useWorkspace()
  const totalCap = sum(facilities, 'capacity')
  const totalUsed = sum(facilities, 'used')
  const freeCap = Math.max(0, totalCap - totalUsed)
  const avgRental = parcels.length
    ? Math.round(sum(parcels, 'rental_cost_inr_sqm_month') / parcels.length)
    : null
  const cards = [
    ['Land & Rental Cost', number(parcels.length), Landmark, 'land',
      avgRental != null ? `${money(avgRental)}/m²/mo avg` : 'Add land & rental listings'],
    ['Active Company Requests', plans.filter(active).length, ClipboardList, 'requests',
      plans.filter(r => r.status === 'Submitted').length + ' awaiting review'],
    ['Total Warehouses', facilities.length, Warehouse, 'nearby', units(totalCap) + ' capacity'],
    ['Available Service Space', units(Math.round(freeCap)), MapPin, 'nearby',
      facilities.length + (facilities.length === 1 ? ' active facility' : ' active facilities')],
  ]
  return <div className="wh-stats">
    {cards.map(([title, value, Icon, page, meta]) =>
      <Link key={title} to={href(page)} className="surface wh-stat">
        <div><span><Icon size={19} /></span><ArrowUpRight size={16} /></div>
        <h2>{title}</h2><strong>{value}</strong><small>{meta}</small>
      </Link>)}
  </div>
}

function LandRentalOverview() {
  const { data: { land_parcels: parcels = [] }, href } = useWorkspace()
  const [metric, setMetric] = useState('rental')
  const series = parcels.slice(0, 8).map(p => ({
    label: p.site_code || p.city || `#${p.id}`,
    name: p.land_location || p.city,
    value: metric === 'rental' ? p.rental_cost_inr_sqm_month : p.land_cost_inr_sqm,
  }))

  return <section className="surface wh-chart">
    <div className="surface-head">
      <div>
        <h2>Land &amp; Rental Cost Overview</h2>
        <small>{parcels.length ? `${parcels.length} registered land listings (INR)` : 'No land records registered yet'}</small>
      </div>
      <div className="inline-actions">
        <select aria-label="Land metric" value={metric} onChange={e => setMetric(e.target.value)}>
          <option value="rental">Rental Cost (/m²/mo)</option>
          <option value="land">Land Cost (/m²)</option>
        </select>
        <Link className="text-action" to={href('land')}>Manage <ArrowRight size={14} /></Link>
      </div>
    </div>
    {series.length ? (
      <ResponsiveContainer width="100%" height={240}>
        <BarChart data={series} margin={{ top: 8, right: 16, left: 4, bottom: 4 }}>
          <CartesianGrid vertical={false} strokeDasharray="3 3" stroke="var(--chart-grid)" />
          <XAxis dataKey="label" tickLine={false} axisLine={false} stroke="var(--chart-tick)" />
          <YAxis tickLine={false} axisLine={false} width={54} stroke="var(--chart-tick)" />
          <Tooltip
            contentStyle={{
              backgroundColor: 'var(--tooltip-bg)',
              borderColor: 'var(--tooltip-border)',
              color: 'var(--ink)',
              borderRadius: '10px',
            }}
            formatter={val => [money(Math.round(val || 0)), metric === 'rental' ? 'Rental /m²/mo' : 'Land /m²']}
          />
          <Bar dataKey="value" fill="#059669" radius={[4, 4, 0, 0]} maxBarSize={36} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    ) : (
      <div className="wh-no-records" style={{ minHeight: 220 }}>
        <Landmark size={24} />
        <p>Add land parcels and rental pricing in Land and Rental Cost.</p>
        <Link className="primary" to={href('land')}>Open Land &amp; Rental Cost</Link>
      </div>
    )}
  </section>
}

function Utilization() {
  const { data: { facilities }, href } = useWorkspace()
  const used = sum(facilities, 'used')
  const capacity = sum(facilities, 'capacity')
  const rate = capacity ? utilization({ used, capacity }) : '0%'
  const pct = utilizationRatio(used, capacity)
  const ringColor = utilizationColor(pct)
  return <section className="surface wh-space">
    <div className="surface-head"><h2>Warehouse Utilization</h2>
      <Link aria-label="Manage nearby warehouse services" to={href('nearby')}><ArrowUpRight size={18} /></Link>
    </div>
    <div className="wh-space-summary" style={{ '--ring-color': ringColor }}>
      <div className="wh-ring" style={{ '--rate': rate, '--ring-color': ringColor }}>
        <div><strong>{rate}</strong><small>Occupied</small></div>
      </div>
      <div><p>Occupied area</p><b>{units(used)}</b><p>Available area</p><b>{units(capacity - used)}</b></div>
    </div>
    <div className="wh-sites">
      {facilities.map(site => {
        const sitePct = utilizationRatio(site.used, site.capacity)
        const tone = sitePct >= 90 ? 'tone-bad' : sitePct >= 75 ? 'tone-warn' : ''
        return <div key={site.id}>
          <p><span title={site.name}>{site.name}</span><b>{utilization(site)}</b></p>
          <progress className={tone} aria-label={site.name} max={site.capacity} value={site.used} />
        </div>
      })}
      {!facilities.length && <Link className="text-action" to={href('nearby')}>Add a warehouse</Link>}
    </div>
    <div className="wh-space-foot">
      <span>{facilities.length} {facilities.length === 1 ? 'facility' : 'facilities'} active</span>
      <Link className="text-action inline-flex items-center gap-1" to={href('nearby')}>
        <MapPin size={14} /> Nearby Services
      </Link>
    </div>
  </section>
}

function CompanyQueue() {
  const { data, href } = useWorkspace()
  const [selection, setSelection] = useState(null)
  const [query, setQuery] = useState('')
  const items = data.plans
  const filtered = [...items.filter(active), ...items.filter(r => !active(r))].filter(row => {
    const q = query.trim().toLowerCase()
    if (!q) return true
    const text = [row.id, row.company, row.city, row.status].join(' ').toLowerCase()
    return text.includes(q)
  })
  const rows = filtered.slice(0, 5)
  const title = 'Company Requests'
  return <section className="surface wh-queue">
    <div className="surface-head"><h2>{title}</h2>
      <Link className="text-action" to={href('requests')}>View all <ArrowRight size={14} /></Link></div>
    {items.length > 0 && (
      <div className="wh-queue-search">
        <Search size={14} aria-hidden="true" />
        <input
          type="search"
          aria-label={`Search ${title.toLowerCase()}`}
          placeholder={`Filter ${title.toLowerCase()}…`}
          value={query}
          onChange={e => setQuery(e.target.value)}
        />
      </div>
    )}
    {rows.length ? <table aria-label={title}>
      <thead><tr><th>Company</th><th>Space</th><th>Status</th><th><span className="sr-only">Actions</span></th></tr></thead>
      <tbody>{rows.map(row => <tr key={row.id}>
        <td><b>{row.company}</b>
          <small>#{row.id} · {row.city}</small></td>
        <td>{units(row.capacity)}</td>
        <td><Badge value={row.status} /></td>
        <td><button className="text-action" aria-label={'Review request ' + row.id}
          onClick={() => setSelection(row)}>{active(row) ? 'Review' : 'View'}<ChevronRight size={14} /></button></td>
      </tr>)}</tbody>
    </table> : <div className="wh-no-records"><Inbox size={23} />
      <p>{query ? 'No matching records.' : 'No company requests yet.'}</p>
      {!query && <Link to={href('requests')} className="text-action">Open Company Requests</Link>}
    </div>}
    {selection && <RecordDialog row={selection} close={() => setSelection(null)} />}
  </section>
}

function RecentActivities() {
  const { activity, href } = useWorkspace()
  const allowed = new Set(['dashboard', 'land', 'requests', 'nearby', 'facilities'])
  const items = activity
    .filter(item => allowed.has(item.page) || item.page === 'facilities')
    .slice(0, 5)
  return <section className="surface recent wh-recent">
    <div className="surface-head"><h2>Recent Activities</h2><small>IST</small></div>
    {items.map(item => <Link key={item.id} to={href(item.page === 'facilities' ? 'nearby' : item.page)}>
      <CheckCircle2 size={17} /><div><b>{item.label}</b><small>{item.detail}</small></div><time>{item.time}</time>
    </Link>)}
    {!items.length && <p className="padded">Your updates will appear here.</p>}
  </section>
}

function NetworkMapPanel() {
  const { data: { facilities = [], land_parcels: parcels = [] }, href } = useWorkspace()
  const markers = [
    ...facilities.filter(f => f.latitude != null && f.longitude != null).map(f => ({
      id: `wh-${f.id}`,
      lat: f.latitude,
      lon: f.longitude,
      category: 'warehouse',
      title: f.name,
      info: {
        warehouse_id: f.id,
        warehouse_name: f.name,
        address: f.address || f.city,
        city: f.city,
        state: f.state,
        warehouse_type: f.warehouse_type,
        capacity: f.capacity,
        available_area: f.available_area ?? Math.max(0, Number(f.capacity || 0) - Number(f.used || 0)),
        monthly_rental_cost_inr: f.monthly_rental_cost_inr,
        status: f.status,
        data_source: f.data_source,
        is_demo: f.is_demo,
      },
      allowRoute: false,
    })),
    ...parcels.filter(p => p.latitude != null && p.longitude != null).map(p => ({
      id: `land-${p.id}`,
      lat: p.latitude,
      lon: p.longitude,
      category: 'land',
      title: p.land_location || p.site_code,
      info: {
        name: p.land_location,
        city: p.city,
        available_area: p.available_area_m2,
        land_cost_inr_sqm: p.land_cost_inr_sqm,
        rental_cost_inr_sqm_month: p.rental_cost_inr_sqm_month,
        data_source: p.data_source,
        is_demo: p.is_demo,
      },
      allowRoute: false,
    })),
  ]

  return (
    <section className="surface padded" style={{ marginTop: 18 }} aria-label="Registered facilities map">
      <div className="surface-head" style={{ padding: '0 0 12px' }}>
        <div>
          <h2>Registered Facilities &amp; Land Footprint</h2>
          <small>Blue pins show your active warehouses · Orange pins show land &amp; rental parcels</small>
        </div>
        <div className="inline-actions">
          <Link className="text-action" to={href('land')}>Land &amp; Rental <ArrowRight size={14} /></Link>
            <Link className="text-action" to={href('nearby')}>Nearby Services <ArrowRight size={14} /></Link>
        </div>
      </div>
      <WarehouseMap
        ariaLabel="Warehouse owner facilities Google Map"
        markers={markers}
        userRole="warehouse"
        legendCategories={['warehouse', 'land', 'selected']}
        height={320}
        emptyMessage="Add facility or land coordinates in Land & Rental Cost or Nearby Warehouse Services to inspect on Google Maps."
      />
    </section>
  )
}

export default function WarehouseDashboard({ report = false }) {
  return <>
    <Indicators />
    <div className="wh-grid">
      <LandRentalOverview />
      <Utilization />
    </div>
    {!report && <div className="wh-grid"><CompanyQueue /><RecentActivities /></div>}
    {!report && <NetworkMapPanel />}
  </>
}
