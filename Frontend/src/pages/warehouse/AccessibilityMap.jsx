import { useMemo, useState } from 'react'
import { LocateFixed, MapPin } from 'lucide-react'
import WarehouseMap from '../../components/map/WarehouseMap'
import { number } from '../../utils/format'

function roadPolylines(road) {
  const geom = road.geometry
  if (geom?.type === 'LineString' && Array.isArray(geom.coordinates)) {
    return [geom.coordinates.map(([lon, lat]) => [lat, lon])]
  }
  if (geom?.type === 'MultiLineString' && Array.isArray(geom.coordinates)) {
    return geom.coordinates.map(line => line.map(([lon, lat]) => [lat, lon]))
  }
  return [[[road.start_lat, road.start_lon], [road.end_lat, road.end_lon]]]
}

export default function AccessibilityMap({ view, selectedId, onSelect }) {
  const [reset, setReset] = useState(0)
  const [visible, setVisible] = useState({
    candidates: true,
    customers: true,
    major: true,
    secondary: true,
    routes: true,
  })

  const { layers, sites, routes } = view
  const selected = sites.find(s => s.candidate_id === selectedId) || sites[0] || null
  const activeRoutes = useMemo(
    () => (selected ? routes.filter(r => r.candidate_id === selected.candidate_id) : []),
    [selected, routes],
  )
  const majorRoads = useMemo(() => layers.roads.filter(r => r.classification === 'major'), [layers.roads])
  const secondaryRoads = useMemo(() => layers.roads.filter(r => r.classification === 'secondary'), [layers.roads])

  const toggle = key => setVisible(prev => ({ ...prev, [key]: !prev[key] }))

  const polygons = useMemo(
    () => layers.boundaries
      .filter(area => area.geometry)
      .map(area => ({
        id: `b-${area.id}`,
        geometry: area.geometry,
        color: '#27659f',
        fillColor: '#27659f',
        fillOpacity: 0.06,
        weight: 2,
        title: area.region_name,
      })),
    [layers.boundaries],
  )

  const polylines = useMemo(() => {
    const items = []
    if (visible.major) {
      majorRoads.forEach(road => {
        roadPolylines(road).forEach((pts, idx) => {
          items.push({
            id: `maj-${road.id}-${idx}`,
            positions: pts,
            color: '#1d4ed8',
            weight: 5,
            opacity: 0.88,
          })
        })
      })
    }
    if (visible.secondary) {
      secondaryRoads.forEach(road => {
        roadPolylines(road).forEach((pts, idx) => {
          items.push({
            id: `sec-${road.id}-${idx}`,
            positions: pts,
            color: '#0e7490',
            weight: 3,
            opacity: 0.82,
          })
        })
      })
    }
    if (visible.routes) {
      activeRoutes.forEach(route => {
        items.push({
          id: `rt-${route.candidate_id}-${route.customer_id}`,
          positions: route.path,
          color: route.within_threshold ? '#16a34a' : '#d97706',
          weight: 4,
          opacity: 0.9,
        })
      })
    }
    return items
  }, [visible.major, visible.secondary, visible.routes, majorRoads, secondaryRoads, activeRoutes])

  const markers = useMemo(() => {
    const list = []
    if (visible.customers) {
      layers.customers.forEach(cust => {
        list.push({
          id: `c-${cust.id}`,
          lat: cust.latitude,
          lon: cust.longitude,
          category: 'customer',
          title: cust.customer_name,
          info: {
            name: `${cust.customer_name} (${cust.customer_id})`,
            address: cust.customer_location,
            data_source: cust.data_source,
            is_demo: cust.is_demo,
          },
          allowRoute: false,
        })
      })
    }
    if (visible.candidates) {
      sites.forEach(site => {
        const isSelected = selected?.candidate_id === site.candidate_id
        list.push({
          id: `s-${site.candidate_id}`,
          lat: site.latitude,
          lon: site.longitude,
          category: 'recommended',
          selected: isSelected,
          title: site.candidate_name,
          info: {
            name: site.candidate_name,
            city: site.city,
            ai_score: site.accessibility_score,
            summary_note: site.nearest_highway
              ? `Nearest highway: ${site.nearest_highway.road_name} (${site.nearest_highway.distance_km} km)`
              : 'Road network analysis',
          },
          onClick: () => onSelect(site.candidate_id),
        })
      })
    }
    return list
  }, [visible.customers, visible.candidates, layers.customers, sites, selected, onSelect])

  const fitPoints = useMemo(() => [
    ...layers.candidates.map(c => [c.latitude, c.longitude]),
    ...layers.customers.map(c => [c.latitude, c.longitude]),
    ...layers.roads.flatMap(r => [[r.start_lat, r.start_lon], [r.end_lat, r.end_lon]]),
  ], [layers])

  return (
    <section className="surface aa-geo" aria-label="Road network accessibility map">
      <div className="surface-head">
        <div>
          <h2>Road network &amp; accessibility map</h2>
          <p className="muted" style={{ margin: '3px 0 0' }}>
            {number(layers.candidates.length)} candidates · {number(layers.customers.length)} customer regions · {number(layers.roads.length)} roads &amp; highways
          </p>
        </div>
        <button type="button" className="text-action" onClick={() => setReset(v => v + 1)}>
          <LocateFixed size={16} /> Fit all
        </button>
      </div>

      <div className="aa-layers" role="group" aria-label="Map layers">
        <button type="button" className="aa-layer-btn" aria-pressed={visible.candidates} onClick={() => toggle('candidates')}>
          <MapPin size={13} /> Candidates ({layers.candidates.length})
        </button>
        <button type="button" className="aa-layer-btn" aria-pressed={visible.customers} onClick={() => toggle('customers')}>
          <i className="aa-swatch customer" /> Customer regions ({layers.customers.length})
        </button>
        <button type="button" className="aa-layer-btn" aria-pressed={visible.major} onClick={() => toggle('major')}>
          <i className="aa-swatch major" /> Major highways ({majorRoads.length})
        </button>
        <button type="button" className="aa-layer-btn" aria-pressed={visible.secondary} onClick={() => toggle('secondary')}>
          <i className="aa-swatch secondary" /> Secondary roads ({secondaryRoads.length})
        </button>
        <button type="button" className="aa-layer-btn" aria-pressed={visible.routes} onClick={() => toggle('routes')}>
          <i className="aa-swatch route" /> Selected routes ({activeRoutes.length})
        </button>
      </div>

      <WarehouseMap
        className="aa-map"
        ariaLabel="Interactive road network Google Map"
        polygons={polygons}
        polylines={polylines}
        markers={markers}
        fitPoints={fitPoints}
        resetTrigger={reset}
        selectedId={selected ? `s-${selected.candidate_id}` : null}
        focus={selected ? { lat: selected.latitude, lon: selected.longitude } : null}
        legendCategories={['recommended', 'customer', 'selected']}
      />
    </section>
  )
}
