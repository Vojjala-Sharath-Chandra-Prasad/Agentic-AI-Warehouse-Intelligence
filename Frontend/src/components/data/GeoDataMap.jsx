import { useMemo, useState } from 'react'
import { Layers, MapPin } from 'lucide-react'
import WarehouseMap from '../map/WarehouseMap'

const LAYER_META = {
  geographic: { label: 'Geographic & Candidates', cat: 'recommended', color: '#16a34a', nameField: 'region_name' },
  population: { label: 'Population Areas', cat: 'service', color: '#7c3aed', nameField: 'area_name' },
  customers: { label: 'Customer Locations', cat: 'customer', color: '#dc2626', nameField: 'customer_name' },
  roads: { label: 'Roads & Highways', cat: 'warehouse', color: '#2563eb', nameField: 'road_name' },
  warehouses: { label: 'Warehouses', cat: 'warehouse', color: '#2563eb', nameField: 'name' },
}

function toLatLonLines(geometry) {
  if (!geometry || !Array.isArray(geometry.coordinates)) return []
  if (geometry.type === 'LineString') {
    return [geometry.coordinates.map(([lon, lat]) => [lat, lon])]
  }
  if (geometry.type === 'MultiLineString') {
    return geometry.coordinates.map(line => line.map(([lon, lat]) => [lat, lon]))
  }
  return []
}

export default function GeoDataMap({ overview, selection, onSelect }) {
  const [hidden, setHidden] = useState([])
  const [reset, setReset] = useState(0)

  const features = useMemo(() => Object.entries(LAYER_META).flatMap(([key, meta]) =>
    (overview.layers[key] || []).map(item => ({
      item,
      key,
      id: `${key}-${item.id}`,
      label: meta.label,
      color: item.region_type === 'Candidate location' ? '#16a34a' : meta.color,
      category: key === 'geographic' && item.region_type === 'Candidate location' ? 'recommended' : meta.cat,
      name: `${item[meta.nameField]} · ${item.region_code || item.customer_id || item.city || item.id}`,
    })),
  ), [overview])

  const active = features.find(f => f.id === selection)
  const visible = features.filter(f => !hidden.includes(f.key) || f.id === selection)

  const { polygons, polylines, circles, markers, fitPoints } = useMemo(() => {
    const polys = []
    const lines = []
    const circs = []
    const mkrs = []
    const fit = []

    for (const feature of visible) {
      const { item, key, id, color, category, name } = feature
      const isActive = feature === active
      const geom = item.geometry

      if (geom && ['Polygon', 'MultiPolygon'].includes(geom.type)) {
        polys.push({
          id: `poly-${id}`,
          geometry: geom,
          color: isActive ? '#0f172a' : color,
          fillColor: color,
          fillOpacity: isActive ? 0.45 : 0.16,
          weight: isActive ? 4 : 2,
          title: name,
          onClick: () => onSelect(id),
        })
      } else if (geom && ['LineString', 'MultiLineString'].includes(geom.type)) {
        toLatLonLines(geom).forEach((positions, idx) => {
          lines.push({
            id: `line-${id}-${idx}`,
            positions,
            color: isActive ? '#0f172a' : color,
            weight: isActive ? 6 : 4,
            onClick: () => onSelect(id),
          })
          fit.push(...positions)
        })
      } else if (key === 'roads' && item.start_lat != null && item.start_lon != null && item.end_lat != null && item.end_lon != null) {
        const positions = [[item.start_lat, item.start_lon], [item.end_lat, item.end_lon]]
        lines.push({
          id: `road-${id}`,
          positions,
          color: isActive ? '#0f172a' : color,
          weight: isActive ? 6 : 4,
          onClick: () => onSelect(id),
        })
        fit.push(...positions)
      }

      if (item.latitude != null && item.longitude != null) {
        if (key === 'population') {
          circs.push({
            id: `pt-${id}`,
            lat: item.latitude,
            lon: item.longitude,
            radius: Math.max(7, Math.log10((item.population || 0) + 10) * 2.4),
            color: isActive ? '#0f172a' : '#ffffff',
            weight: isActive ? 4 : 2,
            fillColor: color,
            fillOpacity: isActive ? 0.95 : 0.85,
            title: name,
            info: {
              name: item.area_name,
              city: item.city,
              summary_note: `Population: ${item.population?.toLocaleString?.() || item.population}`,
              data_source: item.data_source,
              is_demo: item.is_demo,
            },
            onClick: () => onSelect(id),
          })
        } else {
          mkrs.push({
            id,
            lat: item.latitude,
            lon: item.longitude,
            category,
            title: name,
            selected: isActive,
            info: {
              warehouse_id: key === 'warehouses' ? item.id : undefined,
              warehouse_name: item.name || item.region_name || item.customer_name,
              address: item.address || item.customer_location || item.city,
              city: item.city,
              state: item.state,
              capacity: item.capacity,
              available_area: item.available_area ?? (item.capacity != null ? Math.max(0, Number(item.capacity) - Number(item.used || 0)) : undefined),
              monthly_rental_cost_inr: item.monthly_rental_cost_inr,
              warehouse_type: item.warehouse_type || item.region_type || item.segment,
              status: item.status,
              data_source: item.data_source,
              is_demo: item.is_demo,
            },
            onClick: () => onSelect(id),
          })
        }
        fit.push([item.latitude, item.longitude])
      }
    }
    return { polygons: polys, polylines: lines, circles: circs, markers: mkrs, fitPoints: fit }
  }, [visible, active, onSelect])

  const focus = active?.item?.latitude != null && active?.item?.longitude != null
    ? { lat: active.item.latitude, lon: active.item.longitude, zoom: 11 }
    : null

  function toggle(key) {
    if (active?.key === key) onSelect(null)
    setHidden(old => (old.includes(key) && active?.key !== key ? old.filter(k => k !== key) : [...new Set([...old, key])]))
    setReset(v => v + 1)
  }

  return (
    <section className="surface padded dm-map" aria-label="Geographical data map">
      <div className="surface-head">
        <h2><Layers size={18} /> Geographic overview</h2>
        <span className="dm-caption">Powered by Google Maps JavaScript API</span>
      </div>
      <div className="dm-layers">
        {Object.entries(LAYER_META).map(([key, meta]) => (
          <button key={key} type="button" className="dm-layer-pill"
            aria-pressed={!hidden.includes(key) || active?.key === key} onClick={() => toggle(key)}>
            <span className="dm-layer-dot" style={{ background: meta.color }} />
            {meta.label} ({(overview.layers[key] || []).length})
          </button>
        ))}
      </div>

      <div className="dm-map-layout">
        <div>
          <WarehouseMap
            className="planning-map"
            ariaLabel="Geographical data Google Map"
            polygons={polygons}
            polylines={polylines}
            circles={circles}
            markers={markers}
            fitPoints={fitPoints}
            focus={focus}
            resetTrigger={reset}
            selectedId={selection}
            legendCategories={['warehouse', 'recommended', 'service', 'customer', 'selected']}
            emptyMessage="Toggle a data layer above to display geographic coordinates."
          />
          <p className="dm-caption">Google Maps overlays reflect verified database records and DEMO DATA markers separately. Population circles indicate relative population.</p>
        </div>
        <aside className="dm-info-panel" aria-label="Feature information panel">
          <h3><MapPin size={16} /> Feature inspector</h3>
          <select aria-label="Inspect map feature" value={selection || ''} onChange={e => onSelect(e.target.value || null)}>
            <option value="">Choose a feature</option>
            {visible.map(f => <option key={f.id} value={f.id}>{f.name}</option>)}
          </select>
          {active ? <>
            <span className="badge info">{active.label}</span>
            {active.key !== 'roads' && active.item.latitude == null && <p>Coordinates unavailable for this location.</p>}
            <dl className="dm-detail-list">
              {Object.entries(active.item).filter(([key, value]) =>
                !['geometry', 'id', 'version', 'reference', 'date'].includes(key) && value != null,
              ).map(([key, value]) => <div key={key}>
                <dt>{key.replaceAll('_', ' ')}</dt><dd>{String(value)}</dd>
              </div>)}
            </dl>
            <button type="button" className="dm-btn-secondary" onClick={() => onSelect(null)}>Clear selection</button>
          </> : <p className="muted">Select a marker, road, or region. Use the list for overlapping locations and records without coordinates.</p>}
        </aside>
      </div>
    </section>
  )
}
