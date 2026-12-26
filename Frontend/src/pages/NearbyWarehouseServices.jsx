import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowRight, Building2, ExternalLink, Landmark, MapPin, Navigation, Search, Warehouse,
} from 'lucide-react'
import WarehouseMap from '../components/map/WarehouseMap'
import PlaceAutocompleteInput from '../components/map/PlaceAutocompleteInput'
import '../components/data/data.css'
import { Badge } from '../components/tables/Records'
import { useWorkspace } from '../context/workspace'
import { useAuth } from '../context/auth'
import { companyApi } from '../services/company'
import { mapsApi, openInGoogleMapsUrl, SEARCH_RADII_KM, SERVICE_CATEGORY_OPTIONS } from '../services/maps'
import { money, number, units, utilization } from '../utils/format'
import WarehouseRecords from './warehouse/WarehouseRecords'

export default function NearbyWarehouseServices() {
  const { user } = useAuth()
  const { role, data, href } = useWorkspace()
  const isWarehouse = role === 'warehouse'

  const defaultCenter = useMemo(() => {
    const owned = (data.facilities || []).find(f => f.latitude != null && f.longitude != null)
    if (owned) {
      return {
        label: owned.address || owned.city || 'Hyderabad, India',
        latitude: Number(owned.latitude),
        longitude: Number(owned.longitude),
      }
    }
    if (user?.latitude != null && user?.longitude != null) {
      return {
        label: user.address || user.city || 'Hyderabad, India',
        latitude: Number(user.latitude),
        longitude: Number(user.longitude),
      }
    }
    return { label: 'Hyderabad, Telangana, India', latitude: 17.385, longitude: 78.4867 }
  }, [data.facilities, user])

  const [locationText, setLocationText] = useState(defaultCenter.label)
  const [center, setCenter] = useState(defaultCenter)
  const [category, setCategory] = useState('All Categories')
  const [radiusKm, setRadiusKm] = useState(25)
  const [minRating, setMinRating] = useState('')

  const [companyPayload, setCompanyPayload] = useState(null)
  const [nearbyData, setNearbyData] = useState(null)
  const [selectedId, setSelectedId] = useState(null)
  const [routeInfo, setRouteInfo] = useState(null)

  const [query, setQuery] = useState('')
  const [cityFilter, setCityFilter] = useState('')
  const [loading, setLoading] = useState(true)
  const [discovering, setDiscovering] = useState(false)
  const [error, setError] = useState('')

  async function runDiscovery(selectedPlace) {
    const typed = locationText.trim()
    if (!selectedPlace && typed !== center.label && (typed.length < 2 || typed.length > 160)) {
      setError('Enter a city or address between 2 and 160 characters.')
      return
    }
    setDiscovering(true)
    setError('')
    try {
      let place = selectedPlace
      if (!place && typed !== center.label) {
        const result = await mapsApi.searchPlaces({ query: typed, max_results: 1 })
        place = result.places?.[0]
        if (place?.latitude == null || place?.longitude == null) {
          setError('Location not found. Try a different city or address.')
          return
        }
      }
      const next = place ? {
        latitude: Number(place.latitude),
        longitude: Number(place.longitude),
        label: place.formatted_address || place.address || place.name || typed,
      } : center
      const res = await mapsApi.discoverNearby({
        latitude: next.latitude,
        longitude: next.longitude,
        radius_km: radiusKm,
        category: category === 'All Categories' ? null : category,
        min_rating: minRating ? Number(minRating) : null,
        include_google_places: true,
        max_results: 20,
      })
      setCenter(next)
      setLocationText(next.label)
      setRouteInfo(null)
      setSelectedId(null)
      setNearbyData(res)
    } catch (err) {
      const detail = err.response?.data?.detail
      setError(typeof detail === 'string' ? detail : 'Could not run Google Places nearby discovery.')
    } finally {
      setDiscovering(false)
    }
  }

  useEffect(() => {
    const controller = new AbortController()
    const loaders = [
      mapsApi.discoverNearby({
        latitude: defaultCenter.latitude,
        longitude: defaultCenter.longitude,
        radius_km: 25,
        include_google_places: true,
        max_results: 20,
      }, controller.signal),
    ]
    if (!isWarehouse) loaders.push(companyApi.nearbyServices(controller.signal).then(r => r.data))

    Promise.all(loaders)
      .then(([nearbyRes, coRes]) => {
        if (controller.signal.aborted) return
        setNearbyData(nearbyRes)
        if (coRes) setCompanyPayload(coRes)
        setError('')
        setLoading(false)
      })
      .catch(err => {
        if (controller.signal.aborted) return
        const detail = err.response?.data?.detail
        setError(typeof detail === 'string' ? detail : 'Could not load nearby warehouse service data.')
        setLoading(false)
      })
    return () => controller.abort()
  }, [isWarehouse, defaultCenter.latitude, defaultCenter.longitude])

  async function computeMarkerRoute(target) {
    if (target?.lat == null || target?.lon == null) return
    setDiscovering(true)
    setError('')
    try {
      const res = await mapsApi.computeRoute({
        origin_lat: Number(center.latitude),
        origin_lon: Number(center.longitude),
        dest_lat: Number(target.lat),
        dest_lon: Number(target.lon),
        alternatives: true,
      })
      setRouteInfo({ targetName: target.title || target.name, ...res })
    } catch (err) {
      setError(err.response?.data?.detail || 'Google Routes API could not calculate driving distance.')
    } finally {
      setDiscovering(false)
    }
  }

  const companyFacilities = useMemo(() => companyPayload?.facilities || [], [companyPayload])
  const benchmarks = useMemo(() => companyPayload?.land_benchmarks || [], [companyPayload])
  const cities = useMemo(
    () => [...new Set(companyFacilities.map(f => f.city).filter(Boolean))].sort(),
    [companyFacilities],
  )
  const filteredFacilities = useMemo(() => {
    const q = query.trim().toLowerCase()
    return companyFacilities.filter(f => {
      if (cityFilter && f.city !== cityFilter) return false
      if (!q) return true
      return [f.name, f.city, f.provider_name, f.status].join(' ').toLowerCase().includes(q)
    })
  }, [companyFacilities, cityFilter, query])

  const internalList = useMemo(() => nearbyData?.internal_services || [], [nearbyData])
  const googlePlacesList = useMemo(() => nearbyData?.google_places || [], [nearbyData])

  const mapMarkers = useMemo(() => {
    const items = [
      {
        id: 'search-origin',
        lat: center.latitude,
        lon: center.longitude,
        category: 'customer',
        title: `Search Center (${center.label})`,
        info: {
          name: 'Selected Search Origin',
          address: center.label,
          summary_note: `Showing services within ${radiusKm} km`,
        },
        allowRoute: false,
      },
    ]

    internalList.forEach(svc => {
      const isWh = svc.source === 'internal_warehouse'
      items.push({
        id: svc.id,
        lat: svc.latitude,
        lon: svc.longitude,
        category: isWh ? 'warehouse' : 'service',
        selected: selectedId === svc.id,
        title: svc.name,
        info: {
          warehouse_id: svc.warehouse_id,
          warehouse_name: svc.name,
          address: svc.address || svc.city,
          city: svc.city,
          state: svc.state,
          category: svc.category,
          capacity: svc.capacity,
          available_area: svc.available_area,
          straight_line_km: svc.straight_line_km,
          data_source: svc.data_source,
          is_demo: svc.is_demo,
        },
        onClick: () => setSelectedId(svc.id),
      })
    })

    googlePlacesList.forEach(p => {
      const id = `gp-${p.place_id}`
      items.push({
        id,
        lat: p.latitude,
        lon: p.longitude,
        category: 'nearby_red',
        selected: selectedId === id,
        title: p.name,
        info: {
          name: p.name,
          address: p.address,
          city: p.city,
          state: p.state,
          category: category === 'All Categories' ? 'Google Places Service' : category,
          rating: p.rating,
          google_place_id: p.place_id,
          straight_line_km: p.straight_line_km,
          data_source: 'google_places',
        },
        onClick: () => setSelectedId(id),
      })
    })
    return items
  }, [center, radiusKm, internalList, googlePlacesList, selectedId, category])

  const mapPolylines = useMemo(() => {
    const out = []
    if (routeInfo?.path?.length >= 2) {
      out.push({ id: 'nearby-primary', positions: routeInfo.path, color: '#16a34a', weight: 5 })
    }
    ;(routeInfo?.alternatives || []).forEach((alt, i) => {
      if (alt.path?.length >= 2) {
        out.push({ id: `nearby-alt-${i}`, positions: alt.path, color: '#64748b', weight: 3, opacity: 0.7 })
      }
    })
    return out
  }, [routeInfo])

  const radiusCircle = useMemo(() => [{
    id: 'nearby-radius',
    lat: center.latitude,
    lon: center.longitude,
    title: center.label || 'Search Center',
    metersRadius: radiusKm * 1000,
    color: '#2563eb',
    fillColor: '#3b82f6',
    fillOpacity: 0.06,
    weight: 2,
    info: {
      city: center.city || center.label || undefined,
      source_badge: 'Warehouse Center',
    },
  }], [center, radiusKm])

  const myFacilities = data.facilities || []
  const totalCap = myFacilities.reduce((s, f) => s + Number(f.capacity || 0), 0)
  const totalFree = myFacilities.reduce((s, f) => s + Math.max(0, Number(f.capacity || 0) - Number(f.used || 0)), 0)
  const totalAvail = companyFacilities.reduce((s, f) => s + Number(f.available_area || 0), 0)
  const avgRental = benchmarks.length
    ? benchmarks.reduce((s, b) => s + Number(b.avg_rental_inr_sqm_month || 0), 0) / benchmarks.length
    : null

  return (
    <div className="dm-shell">
      {isWarehouse ? (
        <div className="wh-stats">
          <div className="surface wh-stat">
            <div><span><Warehouse size={19} /></span></div>
            <h2>Active Warehouses</h2>
            <strong>{number(myFacilities.length)}</strong>
            <small>Service facilities in your network</small>
          </div>
          <div className="surface wh-stat">
            <div><span><Building2 size={19} /></span></div>
            <h2>Total Capacity</h2>
            <strong>{units(totalCap)}</strong>
            <small>Registered storage footprint</small>
          </div>
          <div className="surface wh-stat">
            <div><span><MapPin size={19} /></span></div>
            <h2>Available Area</h2>
            <strong>{units(Math.round(totalFree))}</strong>
            <small>Ready for company allocation</small>
          </div>
          <div className="surface wh-stat">
            <div><span><Search size={19} /></span></div>
            <h2>Discovered Services</h2>
            <strong>{number(internalList.length + googlePlacesList.length)}</strong>
            <small>Within {radiusKm} km radius</small>
          </div>
        </div>
      ) : (
        <div className="wh-stats">
          <div className="surface wh-stat">
            <div><span><Warehouse size={19} /></span></div>
            <h2>Nearby Facilities</h2>
            <strong>{number(companyFacilities.length)}</strong>
            <small>Active warehouse service locations</small>
          </div>
          <div className="surface wh-stat">
            <div><span><MapPin size={19} /></span></div>
            <h2>Service Cities</h2>
            <strong>{number(cities.length)}</strong>
            <small>Regional logistics coverage</small>
          </div>
          <div className="surface wh-stat">
            <div><span><Building2 size={19} /></span></div>
            <h2>Available Space</h2>
            <strong>{units(Math.round(totalAvail))}</strong>
            <small>Combined open warehouse capacity</small>
          </div>
          <div className="surface wh-stat">
            <div><span><Landmark size={19} /></span></div>
            <h2>Avg Benchmark Rental</h2>
            <strong>{avgRental != null ? money(Math.round(avgRental)) : '—'}</strong>
            <small>Per m² / month across listed cities</small>
          </div>
        </div>
      )}

      <section className="surface padded" aria-label="Google Places nearby discovery filters">
        <div className="surface-head" style={{ padding: '0 0 12px' }}>
          <div>
            <h2>Google Places &amp; Nearby Warehouse Services</h2>
            <p className="muted" style={{ margin: '2px 0 0' }}>Filter by city/address, service category, radius, and Google rating. Internal DB listings and live Google Places are labeled separately.</p>
          </div>
        </div>

        <form className="filters" style={{ marginBottom: 14 }} onSubmit={event => {
          event.preventDefault()
          if (!discovering) void runDiscovery()
        }}>
          <div className="nearby-location">
            <PlaceAutocompleteInput
              aria-label="Center location search"
              value={locationText}
              disabled={discovering}
              onChangeText={setLocationText}
              onPlaceSelect={p => {
                if (p?.latitude != null && p?.longitude != null) {
                  void runDiscovery(p)
                }
              }}
              placeholder="Search city or address"
            />
          </div>
          <select aria-label="Service category" value={category} onChange={e => setCategory(e.target.value)}>
            {SERVICE_CATEGORY_OPTIONS.map(opt => <option key={opt} value={opt}>{opt}</option>)}
          </select>
          <select aria-label="Search radius" value={radiusKm} onChange={e => setRadiusKm(Number(e.target.value))}>
            {SEARCH_RADII_KM.map(km => <option key={km} value={km}>{km} km</option>)}
          </select>
          <select aria-label="Minimum rating" value={minRating} onChange={e => setMinRating(e.target.value)}>
            <option value="">All ratings</option>
            <option value="3.5">3.5★ &amp; above</option>
            <option value="4">4.0★ &amp; above</option>
            <option value="4.5">4.5★ &amp; above</option>
          </select>
          <button
            type="submit"
            className="primary"
            disabled={discovering}
          >
            <Search size={15} /> {discovering ? 'Searching…' : 'Search Nearby'}
          </button>
        </form>

        {error && <p className="auth-error" role="alert" style={{ marginBottom: 10 }}>{error}</p>}
        {nearbyData?.google_notice && <p className="muted" style={{ marginBottom: 10 }}>{nearbyData.google_notice}</p>}
        {loading && !nearbyData && <p role="status">Loading nearby warehouse services…</p>}

        <WarehouseMap
          ariaLabel="Nearby warehouse services Google Map"
          markers={mapMarkers}
          circles={radiusCircle}
          polylines={mapPolylines}
          selectedId={selectedId}
          userRole={role}
          legendCategories={['warehouse', 'customer', 'selected']}
          onAction={(action, m) => {
            if (action === 'route') void computeMarkerRoute(m)
            if (action === 'details') setSelectedId(m.id)
          }}
        />

        {routeInfo && (
          <div className="surface padded" style={{ marginTop: 12, background: 'var(--surface-alt)' }}>
            <strong><Navigation size={15} style={{ display: 'inline', marginRight: 6 }} />Route to {routeInfo.targetName}: {routeInfo.distance_km} km · {routeInfo.travel_time_min} min driving</strong>
            <p className="muted" style={{ margin: '4px 0 0' }}>{routeInfo.disclaimer}</p>
          </div>
        )}
      </section>

      <div className="wh-grid">
        <section className="surface records" aria-label="Registered internal warehouse services">
          <div className="surface-head">
            <div>
              <h2>Internal Facilities &amp; Services ({internalList.length})</h2>
              <small>Verified &amp; DEMO DATA records stored in MySQL</small>
            </div>
          </div>
          {internalList.length ? (
            <div className="scroll-table">
              <table>
                <thead>
                  <tr><th>Name</th><th>Source / Category</th><th>Straight-line</th><th>Actions</th></tr>
                </thead>
                <tbody>
                  {internalList.map(item => (
                    <tr key={item.id}>
                      <td><strong>{item.name}</strong><br /><small>{item.city || item.address}</small></td>
                      <td>
                        <span className="pill ok">{item.is_demo ? 'DEMO DATA' : 'Verified Internal'}</span>
                        <div style={{ fontSize: 12, marginTop: 3 }}>{item.category}</div>
                      </td>
                      <td>{item.straight_line_km != null ? `${item.straight_line_km} km` : '—'}</td>
                      <td>
                        <div className="inline-actions">
                          <button type="button" className="text-action" onClick={() => void computeMarkerRoute({ title: item.name, lat: item.latitude, lon: item.longitude })}>Route</button>
                          <a className="text-action" target="_blank" rel="noreferrer" href={openInGoogleMapsUrl({ latitude: item.latitude, longitude: item.longitude, label: item.address || item.name })}>
                            Maps <ExternalLink size={12} />
                          </a>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : <div className="empty"><Warehouse /><p>No internal services within {radiusKm} km of {locationText}.</p></div>}
        </section>

        <section className="surface records" aria-label="Live Google Places discovery results">
          <div className="surface-head">
            <div>
              <h2>Google Places API (New) Results ({googlePlacesList.length})</h2>
              <small>Live external logistics hubs &amp; support facilities</small>
            </div>
          </div>
          {googlePlacesList.length ? (
            <div className="scroll-table">
              <table>
                <thead>
                  <tr><th>Place</th><th>Rating</th><th>Straight-line</th><th>Actions</th></tr>
                </thead>
                <tbody>
                  {googlePlacesList.map(place => (
                    <tr key={place.place_id}>
                      <td><strong>{place.name}</strong><br /><small>{place.address}</small></td>
                      <td>{place.rating != null ? `★ ${place.rating}` : '—'}</td>
                      <td>{place.straight_line_km != null ? `${place.straight_line_km} km` : '—'}</td>
                      <td>
                        <div className="inline-actions">
                          <button type="button" className="text-action" onClick={() => void computeMarkerRoute({ title: place.name, lat: place.latitude, lon: place.longitude })}>Route</button>
                          <a className="text-action" target="_blank" rel="noreferrer" href={openInGoogleMapsUrl({ latitude: place.latitude, longitude: place.longitude, place_id: place.place_id, label: place.address })}>
                            Maps <ExternalLink size={12} />
                          </a>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="empty">
              <MapPin />
              <p>{nearbyData?.google_notice || 'Search above to view nearby Google Places services.'}</p>
            </div>
          )}
        </section>
      </div>

      {isWarehouse ? (
        <WarehouseRecords page="facilities" title="My Warehouse Facilities & Services" />
      ) : (
        <>
          <section className="surface records" aria-label="Nearby warehouse service directory">
            <div className="surface-head">
              <div>
                <h2>Registered Provider Warehouse Directory ({filteredFacilities.length})</h2>
                <p className="muted" style={{ margin: '2px 0 0' }}>Compare capacity and launch a new establishment request.</p>
              </div>
              <div className="filters">
                <label>
                  <Search size={16} />
                  <input
                    type="search"
                    aria-label="Filter nearby warehouses"
                    placeholder="Search warehouse, provider or city…"
                    value={query}
                    onChange={e => setQuery(e.target.value)}
                  />
                </label>
                {cities.length > 0 && (
                  <select aria-label="Filter by city" value={cityFilter} onChange={e => setCityFilter(e.target.value)}>
                    <option value="">All cities</option>
                    {cities.map(c => <option key={c} value={c}>{c}</option>)}
                  </select>
                )}
              </div>
            </div>

            {filteredFacilities.length ? (
              <div className="scroll-table">
                <table>
                  <thead>
                    <tr>
                      <th>Facility</th>
                      <th>Warehouse Provider</th>
                      <th>Location</th>
                      <th>Capacity</th>
                      <th>Available Space</th>
                      <th>Status</th>
                      <th>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredFacilities.map(row => (
                      <tr key={row.id}>
                        <td data-label="Facility">{row.name}</td>
                        <td data-label="Provider">{row.provider_name}</td>
                        <td data-label="Location">{row.city}</td>
                        <td data-label="Capacity">{units(row.capacity)}</td>
                        <td data-label="Available Space">{units(row.available_area)} ({utilization({ used: row.used, capacity: row.capacity })} used)</td>
                        <td data-label="Status"><Badge value={row.status} /></td>
                        <td data-label="Action">
                          <Link
                            className="text-action inline-flex items-center gap-1"
                            to={href('new') + '?city=' + encodeURIComponent(row.city) + '&provider=' + encodeURIComponent(row.provider_id)}
                          >
                            Request Space <ArrowRight size={14} />
                          </Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="empty">
                <Warehouse />
                <p>{query || cityFilter ? 'No nearby warehouse facilities match your filters.' : 'No warehouse facilities listed yet.'}</p>
                <Link className="primary" to={href('new')}>Request New Warehouse</Link>
              </div>
            )}
          </section>

          {benchmarks.length > 0 && (
            <section className="surface records" aria-label="Regional land and rental cost benchmarks">
              <div className="surface-head">
                <h2>Regional Land &amp; Rental Benchmarks ({benchmarks.length} cities)</h2>
                <span className="muted" style={{ margin: 0 }}>Provided by registered Warehouse Owners</span>
              </div>
              <div className="scroll-table">
                <table>
                  <thead>
                    <tr>
                      <th>City</th>
                      <th>Listings</th>
                      <th>Total Available Area</th>
                      <th>Avg Land Cost (/m²)</th>
                      <th>Avg Rental (/m²/mo)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {benchmarks.map(b => (
                      <tr key={b.city}>
                        <td data-label="City">{b.city}</td>
                        <td data-label="Listings">{number(b.parcel_count)}</td>
                        <td data-label="Available Area">{units(b.total_available_area_m2)}</td>
                        <td data-label="Land Cost">{money(Math.round(b.avg_land_cost_inr_sqm))}</td>
                        <td data-label="Rental Cost">{money(Math.round(b.avg_rental_inr_sqm_month))}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </>
      )}
    </div>
  )
}
