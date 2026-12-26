import { useEffect, useMemo, useState } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router-dom'
import { ClipboardList, FileText, MapPinned, Navigation, Send, Warehouse } from 'lucide-react'
import WarehouseMap from '../../components/map/WarehouseMap'
import Records from '../../components/tables/Records'
import { useAuth } from '../../context/auth'
import { useWorkspace } from '../../context/workspace'
import { mapsApi } from '../../services/maps'
import RecordDialog from '../warehouse/RecordDialog'
import Proposals from './Proposals'
import '../warehouse/inventory.css'

const TABS = [
  ['requests', 'Requests', ClipboardList],
  ['proposals', 'Proposals', FileText],
  ['assigned', 'Assigned Warehouses', Warehouse],
]

export default function MyWarehouses() {
  const { user } = useAuth()
  const { data, href } = useWorkspace()
  const [params, setParams] = useSearchParams()
  const { hash } = useLocation()
  const [review, setReview] = useState(null)
  const [selectedId, setSelectedId] = useState(null)
  const [routeState, setRouteState] = useState(null)
  const [routeErr, setRouteErr] = useState('')

  const paramTab = params.get('tab')
  const activeTab = hash.startsWith('#offer-')
    ? 'proposals'
    : TABS.some(([id]) => id === paramTab)
      ? paramTab
      : 'requests'

  useEffect(() => {
    if (hash.startsWith('#offer-') && paramTab !== 'proposals') {
      setParams({ tab: 'proposals' }, { replace: true })
    }
  }, [hash, paramTab, setParams])

  const counts = {
    requests: (data.plans || []).length,
    proposals: (data.proposals || []).length,
    assigned: (data.facilities || []).length,
  }

  const mapMarkers = useMemo(() => {
    const out = []
    ;(data.plans || []).forEach(req => {
      const coords = req.latitude != null && req.longitude != null
        ? [Number(req.latitude), Number(req.longitude)]
        : data.centres?.[req.city]
      if (!coords) return
      out.push({
        id: `req-${req.id}`,
        lat: coords[0],
        lon: coords[1],
        category: 'customer',
        selected: selectedId === `req-${req.id}`,
        title: `Request #${req.id} · ${req.city}`,
        info: {
          name: `${req.service} (#${req.id})`,
          city: req.city,
          capacity: req.capacity,
          status: req.status,
          summary_note: req.notes,
        },
        onClick: () => setSelectedId(`req-${req.id}`),
      })
    })
    ;(data.facilities || []).forEach(f => {
      const coords = f.latitude != null && f.longitude != null
        ? [Number(f.latitude), Number(f.longitude)]
        : data.centres?.[f.city]
      if (!coords) return
      out.push({
        id: `fac-${f.id}`,
        lat: coords[0],
        lon: coords[1],
        category: 'warehouse',
        selected: selectedId === `fac-${f.id}`,
        title: f.name,
        info: {
          warehouse_id: f.id,
          warehouse_name: f.name,
          address: f.address || f.city,
          city: f.city,
          state: f.state,
          capacity: f.capacity,
          available_area: f.available_area ?? Math.max(0, Number(f.capacity || 0) - Number(f.used || 0)),
          status: f.status,
          data_source: f.data_source,
          is_demo: f.is_demo,
        },
        onClick: () => setSelectedId(`fac-${f.id}`),
      })
    })
    return out
  }, [data.plans, data.facilities, data.centres, selectedId])

  async function computeMarkerRoute(marker) {
    const origLat = user?.latitude ?? mapMarkers.find(m => m.category === 'customer')?.lat
    const origLon = user?.longitude ?? mapMarkers.find(m => m.category === 'customer')?.lon
    if (origLat == null || origLon == null || marker?.lat == null || marker?.lon == null) return
    setRouteErr('')
    try {
      const res = await mapsApi.computeRoute({
        origin_lat: Number(origLat),
        origin_lon: Number(origLon),
        dest_lat: Number(marker.lat),
        dest_lon: Number(marker.lon),
        alternatives: false,
      })
      setRouteState({ name: marker.title, ...res })
    } catch (err) {
      setRouteErr(err.response?.data?.detail || 'Could not compute driving route.')
    }
  }

  return (
    <div className="m8-shell">
      <section className="surface padded" style={{ marginBottom: 14 }} aria-label="My warehouses map overview">
        <div className="surface-head" style={{ padding: '0 0 10px' }}>
          <div>
            <h2>Warehouse Requests &amp; Assigned Locations</h2>
            <small>Red pins mark your requested target regions · Blue pins show assigned warehouses</small>
          </div>
          {routeState && (
            <span className="pill ok">
              <Navigation size={12} style={{ display: 'inline', marginRight: 4 }} />
              {routeState.name}: {routeState.distance_km} km ({routeState.travel_time_min} min)
            </span>
          )}
        </div>
        {routeErr && <p className="auth-error" role="alert">{routeErr}</p>}
        <WarehouseMap
          ariaLabel="My warehouses Google Map"
          height={290}
          markers={mapMarkers}
          polylines={routeState?.path?.length >= 2 ? [{ id: 'co-route', positions: routeState.path, color: '#2563eb', weight: 4 }] : []}
          selectedId={selectedId}
          userRole="company"
          legendCategories={['customer', 'warehouse', 'selected']}
          onAction={(action, m) => {
            if (action === 'route') void computeMarkerRoute(m)
            if (action === 'details') {
              setSelectedId(m.id)
              if (m.id.startsWith('req-')) {
                const reqObj = (data.plans || []).find(r => r.id === Number(m.id.replace('req-', '')))
                if (reqObj) setReview(reqObj)
              }
            }
          }}
        />
      </section>

      <nav className="m8-tabs" aria-label="My Warehouses sections">
        {TABS.map(([id, label, Icon]) => (
          <button
            key={id}
            type="button"
            className={activeTab === id ? 'active' : ''}
            aria-pressed={activeTab === id}
            onClick={() => setParams({ tab: id }, { replace: true })}
          >
            <Icon size={15} aria-hidden="true" />
            {label} ({counts[id]})
          </button>
        ))}
      </nav>

      {activeTab === 'requests' && (
        <>
          <Records
            type="plans"
            rows={data.plans || []}
            title="Submitted Warehouse Requests"
            tools={
              <Link className="primary" to={href('new')}>
                <Send size={15} /> Request New Warehouse
              </Link>
            }
            action={row => (
              <button type="button" className="text-action" onClick={() => setReview(row)}>
                Details
              </button>
            )}
          />
          {review && <RecordDialog row={review} close={() => setReview(null)} />}
        </>
      )}

      {activeTab === 'proposals' && <Proposals />}

      {activeTab === 'assigned' && (
        <Records
          type="facilities"
          rows={data.facilities || []}
          title="Assigned Warehouses"
          tools={
            <Link className="primary" to={href('nearby')}>
              <MapPinned size={15} /> Nearby Warehouse Services
            </Link>
          }
        />
      )}
    </div>
  )
}
