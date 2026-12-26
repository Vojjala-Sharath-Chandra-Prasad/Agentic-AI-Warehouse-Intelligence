import { useMemo, useState } from 'react'
import { LocateFixed } from 'lucide-react'
import WarehouseMap from '../../components/map/WarehouseMap'
import { number } from '../../utils/format'

const densityColor = density => (density >= 8000 ? '#00614f' : density >= 4000 ? '#059d80' : '#17afde')

export default function PopulationMap({ closePopupKey = 0, view, selected, choose, peak }) {
  const [reset, setReset] = useState(0)
  const { candidates, boundaries, population, rows, firstBySite } = view

  const polygons = useMemo(
    () => boundaries.map(area => ({
      id: `b-${area.id}`,
      geometry: area.geometry,
      color: '#27659f',
      fillColor: '#27659f',
      fillOpacity: 0.07,
      weight: 2,
      title: area.region_name,
    })),
    [boundaries],
  )

  const circles = useMemo(
    () => population.map(region => {
      const radius = 7 + Math.sqrt(region.population / (peak || 1)) * 15
      const active = selected?.id === region.id
      return {
        id: `p-${region.id}`,
        lat: region.latitude,
        lon: region.longitude,
        radius,
        color: active ? '#0f172a' : '#ffffff',
        weight: active ? 4 : 2,
        fillColor: densityColor(region.density_per_km2),
        fillOpacity: 0.85,
        title: region.area_name,
        info: {
          name: region.area_name,
          city: region.city,
          summary_note: `${number(region.population)} residents · ${number(region.density_per_km2)}/km²`,
          data_source: region.data_source,
          is_demo: region.is_demo,
        },
        onClick: () => choose(rows.find(row => row.id === region.id)),
      }
    }),
    [population, peak, selected, rows, choose],
  )

  const markers = useMemo(
    () => candidates.map(site => ({
      id: `site-${site.id}`,
      lat: site.latitude,
      lon: site.longitude,
      category: 'recommended',
      title: site.region_name,
      info: {
        name: site.region_name,
        city: site.city,
        summary_note: `Candidate warehouse (${site.latitude.toFixed(4)}, ${site.longitude.toFixed(4)})`,
      },
      onClick: () => choose(firstBySite.get(site.id) ?? null),
    })),
    [candidates, firstBySite, choose],
  )

  const fitPoints = useMemo(
    () => [...population, ...candidates].map(item => [item.latitude, item.longitude]),
    [population, candidates],
  )

  const focusPoint = selected?.site ?? selected
  const focus = focusPoint?.latitude != null && focusPoint?.longitude != null
    ? { lat: focusPoint.latitude, lon: focusPoint.longitude }
    : null

  return (
    <section className="surface pa-geo" aria-label="Population distribution">
      <div className="surface-head">
        <div>
          <h2>Population distribution</h2>
          <p className="muted">{number(candidates.length)} candidate sites · {number(boundaries.length)} boundaries</p>
        </div>
        <button type="button" className="text-action" onClick={() => setReset(v => v + 1)}>
          <LocateFixed size={16} /> Fit all
        </button>
      </div>

      <WarehouseMap
        className="pa-map"
        ariaLabel="Population distribution Google Map"
        polygons={polygons}
        circles={circles}
        markers={markers}
        fitPoints={fitPoints}
        resetTrigger={reset}
        closePopupKey={closePopupKey}
        focus={focus}
        legendCategories={['recommended', 'service', 'selected']}
      />

      <div className="pa-legend">
        <span>Circle size shows population</span>
        <div>
          <b>People/km²</b>
          {['Under 4,000', '4,000–7,999', '8,000+'].map((label, i) => (
            <span key={label}><i style={{ background: densityColor(i * 4000) }} />{label}</span>
          ))}
        </div>
      </div>
    </section>
  )
}
