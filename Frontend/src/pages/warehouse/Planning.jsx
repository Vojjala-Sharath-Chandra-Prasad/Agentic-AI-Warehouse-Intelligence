import { useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { ArrowRight, ExternalLink, MapPin, Navigation, Search } from 'lucide-react'
import WarehouseMap from '../../components/map/WarehouseMap'
import PlaceAutocompleteInput from '../../components/map/PlaceAutocompleteInput'
import { useWorkspace } from '../../context/workspace'
import { mapsApi, SEARCH_RADII_KM } from '../../services/maps'
import { companyAnalysisPath } from '../../routes/portals'

const CITY_CENTRES = [
  ['Bengaluru', [12.9716, 77.5946]],
  ['Chennai', [13.0827, 80.2707]],
  ['Delhi', [28.6139, 77.209]],
  ['Hyderabad', [17.385, 78.4867]],
  ['Mumbai', [19.076, 72.8777]],
  ['Pune', [18.5204, 73.8567]],
]

export function LocationsMap({ sites = [], selectedCity = '' }) {
  const { role } = useWorkspace()
  const focusCity = selectedCity || sites[0]?.city || ''
  const [selectedId, setSelectedId] = useState(null)

  const matched = useMemo(() => {
    const out = []
    sites.forEach(s => {
      if (s.latitude != null && s.longitude != null) {
        out.push({ ...s, lat: s.latitude, lon: s.longitude })
        return
      }
      const c = CITY_CENTRES.find(([name]) => String(s.city || '').toLowerCase().includes(name.toLowerCase()))
      if (c) out.push({ ...s, lat: c[1][0], lon: c[1][1] })
    })
    return out
  }, [sites])

  const markers = useMemo(() => matched.map(s => ({
    id: `wh-${s.id}`,
    lat: s.lat,
    lon: s.lon,
    category: 'warehouse',
    selected: selectedId === `wh-${s.id}`,
    title: s.name,
    info: {
      warehouse_id: s.id,
      warehouse_name: s.name,
      address: s.address || s.city,
      city: s.city,
      state: s.state,
      warehouse_type: s.warehouse_type,
      capacity: s.capacity,
      available_area: s.available_area ?? (s.capacity != null ? Math.max(0, Number(s.capacity) - Number(s.used || 0)) : undefined),
      monthly_rental_cost_inr: s.monthly_rental_cost_inr,
      status: s.status || s.availability_status,
      data_source: s.data_source,
      is_demo: s.is_demo,
    },
    onClick: () => setSelectedId(`wh-${s.id}`),
  })), [matched, selectedId])

  const cityPt = CITY_CENTRES.find(([name]) => focusCity.toLowerCase().includes(name.toLowerCase()))?.[1]
  const focus = cityPt ? { lat: cityPt[0], lon: cityPt[1], zoom: 9 } : null

  return (
    <div className="map-card">
      <div className="map-top">
        <strong>India Logistics Regions &amp; Facilities</strong>
        <span>{focusCity || 'Pan-India'} · {matched.length} mapped</span>
      </div>
      <WarehouseMap
        className="planning-map"
        ariaLabel="Logistics warehouse facilities Google Map"
        markers={markers}
        focus={focus}
        selectedId={selectedId}
        userRole={role}
        legendCategories={['warehouse', 'recommended', 'land', 'service', 'selected']}
      />
    </div>
  )
}

export default function Planning() {
  const { role, data: { plans = [], facilities = [], proposals = [], land_parcels: parcels = [] }, href } = useWorkspace()
  const [search] = useSearchParams()
  const activeProposal = proposals.find(p => String(p.id) === search.get('proposal')) || proposals[0] || null
  const proposalSites = useMemo(() => activeProposal?.analysis?.sites || [], [activeProposal])
  const [selectedProposalSite, setSelectedProposalSite] = useState(null)
  const [city, setCity] = useState(plans[0]?.city || 'Hyderabad, Telangana')
  const [selectedPlace, setSelectedPlace] = useState({ latitude: 17.385, longitude: 78.4867, name: 'Hyderabad' })
  const [radiusKm, setRadiusKm] = useState(25)
  const [searchResult, setSearchResult] = useState(null)
  const [routeResult, setRouteResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [selectedId, setSelectedId] = useState(null)

  async function lookupGoogleMaps(e) {
    e?.preventDefault?.()
    if (!city.trim()) return
    setBusy(true)
    setErr('')
    setRouteResult(null)
    try {
      let center = selectedPlace
      if (!center || center.latitude == null || center.longitude == null) {
        const res = await mapsApi.searchPlaces({ query: `${city.trim()}, India`, max_results: 3 })
        const first = res?.places?.[0]
        if (first) {
          center = first
          setSelectedPlace(first)
        }
      }
      if (!center || center.latitude == null) {
        setErr('Select a suggestion from Google Places or enter a valid Indian city to discover hubs.')
        setBusy(false)
        return
      }
      const nearby = await mapsApi.discoverNearby({
        latitude: Number(center.latitude),
        longitude: Number(center.longitude),
        radius_km: radiusKm,
        category: 'Warehouses',
        max_results: 8,
      })
      setSearchResult({ center, nearby })
    } catch (error) {
      setErr(error.response?.data?.detail || 'Google Places request could not complete.')
    } finally {
      setBusy(false)
    }
  }

  async function previewRouteToMarker(marker) {
    const orig = searchResult?.center || selectedPlace
    if (!orig?.latitude || !orig?.longitude || marker?.lat == null || marker?.lon == null) return
    setBusy(true)
    setErr('')
    try {
      const res = await mapsApi.computeRoute({
        origin_lat: Number(orig.latitude),
        origin_lon: Number(orig.longitude),
        dest_lat: Number(marker.lat),
        dest_lon: Number(marker.lon),
        alternatives: true,
      })
      setRouteResult({ target: marker.title, ...res })
    } catch (error) {
      setErr(error.response?.data?.detail || 'Google Routes API could not calculate driving route.')
    } finally {
      setBusy(false)
    }
  }

  const markers = useMemo(() => {
    const items = []
    if (selectedPlace?.latitude != null && selectedPlace?.longitude != null) {
      items.push({
        id: 'target-center',
        lat: selectedPlace.latitude,
        lon: selectedPlace.longitude,
        category: 'customer',
        title: selectedPlace.name || city,
        info: {
          name: selectedPlace.name || city,
          address: selectedPlace.formatted_address || city,
          city: selectedPlace.city,
          google_place_id: selectedPlace.place_id,
          data_source: 'google_places',
        },
        allowRoute: false,
      })
    }
    facilities.forEach(f => {
      if (f.latitude != null && f.longitude != null) {
        items.push({
          id: `fac-${f.id}`,
          lat: f.latitude,
          lon: f.longitude,
          category: 'warehouse',
          selected: selectedId === `fac-${f.id}`,
          title: f.name,
          info: {
            warehouse_id: f.id,
            warehouse_name: f.name,
            address: f.address || f.city,
            city: f.city,
            state: f.state,
            warehouse_type: f.warehouse_type,
            capacity: f.capacity,
            available_area: f.available_area,
            monthly_rental_cost_inr: f.monthly_rental_cost_inr,
            status: f.status,
            data_source: f.data_source,
            is_demo: f.is_demo,
          },
          onClick: () => setSelectedId(`fac-${f.id}`),
        })
      }
    })
    parcels.forEach(p => {
      if (p.latitude != null && p.longitude != null) {
        items.push({
          id: `land-${p.id}`,
          lat: p.latitude,
          lon: p.longitude,
          category: 'land',
          selected: selectedId === `land-${p.id}`,
          title: p.land_location || p.site_code,
          info: {
            name: p.land_location,
            city: p.city,
            land_cost_inr_sqm: p.land_cost_inr_sqm,
            rental_cost_inr_sqm_month: p.rental_cost_inr_sqm_month,
            available_area: p.available_area_m2,
            data_source: p.data_source,
            is_demo: p.is_demo,
          },
          onClick: () => setSelectedId(`land-${p.id}`),
        })
      }
    })
    ;(searchResult?.nearby?.google_places || []).forEach(p => {
      items.push({
        id: `gp-${p.place_id}`,
        lat: p.latitude,
        lon: p.longitude,
        category: 'service',
        selected: selectedId === `gp-${p.place_id}`,
        title: p.name,
        info: {
          name: p.name,
          address: p.address,
          city: p.city,
          state: p.state,
          rating: p.rating,
          google_place_id: p.place_id,
          straight_line_km: p.straight_line_km,
          data_source: 'google_places',
        },
        onClick: () => setSelectedId(`gp-${p.place_id}`),
      })
    })
    proposalSites.forEach(site => {
      const c = CITY_CENTRES.find(([name]) => String(site.city || '').toLowerCase().includes(name.toLowerCase()))?.[1]
      if (!c) return
      const pid = `prop-${site.id}`
      items.push({
        id: pid,
        lat: c[0],
        lon: c[1],
        category: 'recommended',
        selected: selectedId === pid || selectedProposalSite === site.id,
        title: site.name,
        info: {
          name: site.name,
          city: site.city,
          ai_score: site.score,
          summary_note: `Proposed warehouse · ${site.freight_km} km freight · ${site.eligible ? 'Eligible' : 'Review'}`,
        },
        onClick: () => {
          setSelectedId(pid)
          setSelectedProposalSite(site.id)
        },
      })
    })
    return items
  }, [selectedPlace, city, facilities, parcels, searchResult, proposalSites, selectedId, selectedProposalSite])

  const polylines = useMemo(() => {
    const lines = []
    if (routeResult?.path?.length >= 2) {
      lines.push({ id: 'plan-primary-route', positions: routeResult.path, color: '#16a34a', weight: 5 })
    }
    ;(routeResult?.alternatives || []).forEach((alt, idx) => {
      if (alt.path?.length >= 2) {
        lines.push({ id: `plan-alt-${idx}`, positions: alt.path, color: '#64748b', weight: 3, opacity: 0.7 })
      }
    })
    return lines
  }, [routeResult])

  const circles = useMemo(() => {
    if (selectedPlace?.latitude == null || selectedPlace?.longitude == null) return []
    return [{
      id: 'search-radius-ring',
      lat: selectedPlace.latitude,
      lon: selectedPlace.longitude,
      metersRadius: radiusKm * 1000,
      color: '#2563eb',
      fillColor: '#3b82f6',
      fillOpacity: 0.06,
      weight: 2,
    }]
  }, [selectedPlace, radiusKm])

  return (
    <div className="split-page">
      <section className="surface padded">
        <div className="surface-head">
          <div>
            <h2>AI Location Planning &amp; Google Maps Discovery</h2>
            <p className="muted">Search hubs with Google Places API (New), inspect land &amp; warehouse capacity, and compute driving routes before launching multi-agent optimization.</p>
          </div>
          {role === 'company' && (
            <Link className="primary" to={companyAnalysisPath}>
              Launch Coordinator Agent <ArrowRight size={15} />
            </Link>
          )}
        </div>

        <form onSubmit={lookupGoogleMaps} className="filters" style={{ marginBottom: 14, flexWrap: 'wrap', gap: 10 }}>
          <div style={{ flex: '1 1 280px', minWidth: 240 }}>
            <PlaceAutocompleteInput
              aria-label="Target warehouse region"
              value={city}
              onChangeText={setCity}
              onPlaceSelect={p => {
                if (p) {
                  setSelectedPlace(p)
                  if (p.formatted_address) setCity(p.formatted_address)
                }
              }}
              placeholder="Search city or industrial park (e.g., Sriperumbudur, Pune)…"
            />
          </div>
          <select aria-label="Search radius" value={radiusKm} onChange={e => setRadiusKm(Number(e.target.value))}>
            {SEARCH_RADII_KM.map(r => <option key={r} value={r}>Within {r} km</option>)}
          </select>
          <button type="submit" className="primary" disabled={busy}>
            <Search size={15} /> {busy ? 'Searching…' : 'Find Nearby Hubs'}
          </button>
        </form>

        {err && <p className="auth-error" role="alert" style={{ marginBottom: 12 }}>{err}</p>}
        {searchResult?.nearby?.google_notice && (
          <p className="muted" style={{ marginBottom: 10 }}>{searchResult.nearby.google_notice}</p>
        )}

        <WarehouseMap
          ariaLabel="AI Location Planning Google Map"
          markers={markers}
          circles={circles}
          polylines={polylines}
          selectedId={selectedId}
          userRole={role}
          legendCategories={['warehouse', 'land', 'service', 'customer', 'selected']}
          onAction={(action, marker) => {
            if (action === 'route') void previewRouteToMarker(marker)
            if (action === 'details') setSelectedId(marker.id)
          }}
        />

        {routeResult && (
          <div className="surface padded" style={{ marginTop: 12, background: 'var(--surface-alt)' }}>
            <strong><Navigation size={15} style={{ display: 'inline', marginRight: 6 }} />Route to {routeResult.target}: {routeResult.distance_km} km · {routeResult.travel_time_min} min drive</strong>
            {routeResult.alternatives?.length > 0 && (
              <p className="muted" style={{ margin: '4px 0 0' }}>
                {routeResult.alternatives.length} alternative route shown on map · {routeResult.disclaimer}
              </p>
            )}
          </div>
        )}

        {activeProposal && proposalSites.length > 0 && (
          <section className="surface padded" style={{ marginTop: 14 }} aria-label="Proposal site comparison">
            <div className="surface-head" style={{ padding: '0 0 10px' }}>
              <div>
                <h2>Proposal Comparison — Request #{activeProposal.request}</h2>
                <small>{activeProposal.provider} · {activeProposal.status}</small>
              </div>
              <Link className="primary" to={href('my-warehouses') + '?tab=proposals#offer-' + activeProposal.id}>
                Review proposal <ArrowRight size={15} />
              </Link>
            </div>
            <div className="scroll-table">
              <table>
                <thead>
                  <tr>
                    <th>Warehouse Site</th>
                    <th>City</th>
                    <th>Suitability</th>
                    <th>Freight Dist</th>
                    <th>Focus</th>
                  </tr>
                </thead>
                <tbody>
                  {proposalSites.map(site => {
                    const active = (selectedProposalSite ?? proposalSites[0]?.id) === site.id
                    return (
                      <tr key={site.id}>
                        <td><strong>{site.name}</strong></td>
                        <td>{site.city}</td>
                        <td>{site.score}/100</td>
                        <td>{site.freight_km} km</td>
                        <td>
                          <button
                            type="button"
                            className="text-action"
                            aria-pressed={active}
                            onClick={() => {
                              setSelectedProposalSite(site.id)
                              setSelectedId(`prop-${site.id}`)
                            }}
                          >
                            {active ? 'Selected' : 'Inspect'}
                          </button>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </section>
        )}
      </section>

      <aside className="surface padded">
        <div className="surface-head">
          <h2>Nearby Logistics &amp; Hubs</h2>
          <span className="pill ok">{radiusKm} km radius</span>
        </div>

        {(searchResult?.nearby?.internal_services || []).length > 0 && (
          <div style={{ marginBottom: 16 }}>
            <h3 style={{ fontSize: '0.88rem', marginBottom: 6 }}>Registered Internal Warehouses &amp; Services</h3>
            <ul className="region-list">
              {searchResult.nearby.internal_services.slice(0, 6).map(item => (
                <li key={item.id}>
                  <strong>{item.name}</strong>
                  <span>{item.city || item.address} · {item.straight_line_km} km straight-line · {item.is_demo ? 'DEMO DATA' : 'Verified'}</span>
                </li>
              ))}
            </ul>
          </div>
        )}

        {(searchResult?.nearby?.google_places || []).length > 0 ? (
          <div>
            <h3 style={{ fontSize: '0.88rem', marginBottom: 6 }}>Google Places API (New) Results</h3>
            <ul className="region-list">
              {searchResult.nearby.google_places.map(place => (
                <li key={place.place_id} style={{ display: 'grid', gap: 4 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 6 }}>
                    <strong><MapPin size={13} style={{ display: 'inline', marginRight: 4 }} />{place.name}</strong>
                    <button
                      type="button"
                      className="text-action"
                      onClick={() => void previewRouteToMarker({
                        title: place.name,
                        lat: place.latitude,
                        lon: place.longitude,
                      })}
                    >
                      Route
                    </button>
                  </div>
                  <span>{place.address}{place.rating != null ? ` · ★ ${place.rating}` : ''}</span>
                  <a
                    href={`https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${place.latitude},${place.longitude}`)}&query_place_id=${encodeURIComponent(place.place_id)}`}
                    target="_blank"
                    rel="noreferrer"
                    className="text-action"
                    style={{ fontSize: '0.78rem' }}
                  >
                    Open in Google Maps <ExternalLink size={11} />
                  </a>
                </li>
              ))}
            </ul>
          </div>
        ) : (
          <p className="muted">Run a Google Places lookup above or click any warehouse pin to compare facilities and calculate routes. Need full multi-factor scoring? Open the Coordinator Agent.</p>
        )}

        {role === 'company' && (
          <div style={{ marginTop: 16 }}>
            <Link className="primary" style={{ width: '100%', justifyContent: 'center' }} to={href('new')}>
              Submit Warehouse Establishment Request
            </Link>
          </div>
        )}
      </aside>
    </div>
  )
}
