import { useMemo, useState } from 'react'
import { LocateFixed, MapPin, Navigation } from 'lucide-react'
import WarehouseMap from '../../components/map/WarehouseMap'
import { number } from '../../utils/format'

export default function CoordinatorMap({ recommendations, selectedId, onSelect, originInfo = null }) {
  const [showParks, setShowParks] = useState(true)
  const [reset, setReset] = useState(0)

  const mapped = useMemo(
    () => recommendations.filter(r => r.latitude != null && r.longitude != null),
    [recommendations],
  )
  const selected = recommendations.find(r => r.candidate_id === selectedId) || recommendations[0] || null
  const routePath = Array.isArray(selected?.route_path) && selected.route_path.length >= 2 ? selected.route_path : null
  const parks = useMemo(
    () => (Array.isArray(selected?.nearby_logistics_parks) ? selected.nearby_logistics_parks : []),
    [selected],
  )

  const polylines = useMemo(() => {
    if (!routePath) return []
    return [{
      id: 'coord-route',
      positions: routePath,
      color: '#16a34a',
      weight: 5,
      opacity: 0.92,
    }]
  }, [routePath])

  const markers = useMemo(() => {
    const items = []
    if (originInfo?.latitude != null && originInfo?.longitude != null) {
      items.push({
        id: 'coord-origin',
        lat: originInfo.latitude,
        lon: originInfo.longitude,
        category: 'customer',
        title: `Target Region: ${originInfo.formatted_address || 'Requested Area'}`,
        info: {
          name: 'Requested Target Region',
          address: originInfo.formatted_address,
          data_source: originInfo.source || 'google_places',
          summary_note: 'Company target center for route calculations',
        },
        allowRoute: false,
      })
    }

    mapped.forEach(site => {
      const isSelected = selected?.candidate_id === site.candidate_id
      items.push({
        id: `site-${site.candidate_id}`,
        lat: site.latitude,
        lon: site.longitude,
        category: 'recommended',
        selected: isSelected,
        title: `#${site.rank} ${site.location_name}`,
        info: {
          name: `#${site.rank} · ${site.location_name}`,
          city: site.city,
          overall_score: site.overall_score,
          distance_km: site.google_drive_distance_km,
          travel_time_min: site.google_drive_duration_min,
          summary_note: `Pop: ${site.population_score ?? '—'} · Demand: ${site.demand_score ?? '—'} · Access: ${site.accessibility_score ?? '—'} · Cost: ${site.cost_score ?? '—'}`,
          data_source: site.routing_source === 'google_routes' ? 'Google Routes API' : 'Agent Analysis',
        },
        onClick: () => onSelect(site.candidate_id),
      })
    })

    if (showParks) {
      parks.forEach((park, idx) => {
        if (park.latitude == null || park.longitude == null) return
        items.push({
          id: `park-${park.place_id || idx}`,
          lat: park.latitude,
          lon: park.longitude,
          category: 'service',
          title: park.name,
          info: {
            name: park.name,
            address: park.address,
            rating: park.rating,
            google_place_id: park.place_id,
            category: 'Logistics service (Google Places)',
            data_source: 'google_places',
          },
          allowRoute: false,
        })
      })
    }
    return items
  }, [originInfo, mapped, selected, showParks, parks, onSelect])

  const fitPoints = useMemo(() => {
    const pts = mapped.map(m => [m.latitude, m.longitude])
    if (originInfo?.latitude != null && originInfo?.longitude != null) {
      pts.push([originInfo.latitude, originInfo.longitude])
    }
    if (routePath) pts.push(...routePath)
    return pts
  }, [mapped, originInfo, routePath])

  return (
    <section className="surface aa-geo" aria-label="Recommended locations map">
      <div className="surface-head">
        <div>
          <h2>Recommended locations map</h2>
          <p className="muted" style={{ margin: '3px 0 0' }}>
            {number(mapped.length)} mapped locations · Click a marker to inspect score breakdown
            {selected?.google_drive_distance_km != null && ` · ${selected.google_drive_distance_km} km drive (${selected.google_drive_duration_min} min)`}
          </p>
        </div>
        <div className="inline-actions">
          {parks.length > 0 && (
            <button type="button" className="text-action" aria-pressed={showParks} onClick={() => setShowParks(v => !v)}>
              <MapPin size={15} /> {showParks ? 'Hide' : 'Show'} logistics parks ({parks.length})
            </button>
          )}
          <button type="button" className="text-action" onClick={() => setReset(v => v + 1)}>
            <LocateFixed size={16} /> Fit all
          </button>
        </div>
      </div>

      <WarehouseMap
        className="ca-map"
        ariaLabel="Recommended warehouse locations Google Map"
        markers={markers}
        polylines={polylines}
        fitPoints={fitPoints}
        resetTrigger={reset}
        selectedId={selected ? `site-${selected.candidate_id}` : null}
        focus={selected?.latitude != null && selected?.longitude != null ? { lat: selected.latitude, lon: selected.longitude } : null}
        legendCategories={['recommended', 'customer', 'service', 'selected']}
        userRole="company"
        onAction={(action, marker) => {
          if (action === 'details' && marker?.id?.startsWith('site-')) {
            onSelect(Number(marker.id.replace('site-', '')))
          }
        }}
      />

      {routePath && (
        <p className="muted" style={{ margin: 0, display: 'flex', alignItems: 'center', gap: 6 }}>
          <Navigation size={13} /> Green route polyline shows driving corridor returned by Google Routes API.
        </p>
      )}
    </section>
  )
}
