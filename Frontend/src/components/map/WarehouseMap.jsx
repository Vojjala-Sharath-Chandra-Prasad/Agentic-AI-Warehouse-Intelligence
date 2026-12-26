import { useEffect, useMemo, useRef, useState } from 'react'
import { AlertTriangle, Globe, Layers, LocateFixed, Loader2, MapPin } from 'lucide-react'
import {
  getFrontendMapId,
  hasFrontendMapsKey,
  loadMapsLibraries,
  subscribeMapsAuthFailure,
} from '../../services/googleMapsLoader'
import { MAP_CATEGORIES, openInGoogleMapsUrl } from '../../services/maps'
import { money, number, units } from '../../utils/format'
import './warehouse-map.css'

const DEFAULT_CENTER = { lat: 20.5937, lng: 78.9629 }
const DEFAULT_ZOOM = 5

function escapeHtml(value) {
  if (value == null) return ''
  return String(value)
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;')
}

function geometryRings(geometry) {
  if (!geometry || !Array.isArray(geometry.coordinates)) return []
  if (geometry.type === 'Polygon') {
    return geometry.coordinates.map(ring => ring.map(([lng, lat]) => ({ lat, lng })))
  }
  if (geometry.type === 'MultiPolygon') {
    const out = []
    geometry.coordinates.forEach(poly => {
      poly.forEach(ring => out.push(ring.map(([lng, lat]) => ({ lat, lng }))))
    })
    return out
  }
  return []
}

function pinSvg(fill, stroke, selected = false) {
  const width = selected ? 34 : 28
  const height = selected ? 44 : 36
  const strokeColor = selected ? '#f59e0b' : stroke
  const strokeWidth = selected ? 2.5 : 1.6
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 28 36">
    <path d="M14 1.5C7.65 1.5 2.5 6.65 2.5 13c0 8.15 10.1 19.8 10.53 20.3a1.3 1.3 0 0 0 1.94 0C15.4 32.8 25.5 21.15 25.5 13 25.5 6.65 20.35 1.5 14 1.5z" fill="${fill}" stroke="${strokeColor}" stroke-width="${strokeWidth}"/>
    <circle cx="14" cy="13" r="4.8" fill="#ffffff"/>
  </svg>`
  return {
    url: `data:image/svg+xml;charset=UTF-8,${encodeURIComponent(svg)}`,
    width,
    height,
  }
}

function buildInfoNode(marker, { userRole, onAction }) {
  const wrap = document.createElement('div')
  wrap.className = 'wm-info'

  const meta = marker.info || marker.popupData || {}
  const title = marker.title || meta.warehouse_name || meta.name || meta.region_name || 'Location'
  const isDemo = Boolean(meta.is_demo || meta.data_source === 'DEMO DATA')
  const badgeText = meta.source_badge || (isDemo ? 'DEMO DATA' : (meta.data_source === 'google_places' ? 'Google Places' : 'Verified'))
  const cityState = [meta.city, meta.state].filter(Boolean).join(', ')

  const rows = []
  if (meta.warehouse_id != null) rows.push(['Warehouse ID', `#${meta.warehouse_id}`])
  if (meta.address) rows.push(['Address', meta.address])
  if (cityState) rows.push(['City / State', cityState])
  if (marker.lat != null && marker.lon != null && Number.isFinite(Number(marker.lat)) && Number.isFinite(Number(marker.lon))) {
    rows.push(['Coordinates', `${Number(marker.lat).toFixed(6)}, ${Number(marker.lon).toFixed(6)}`])
  }
  if (meta.warehouse_type || meta.category || meta.service_category) {
    rows.push(['Type', meta.warehouse_type || meta.category || meta.service_category])
  }
  if (meta.capacity != null) rows.push(['Total Capacity', units(meta.capacity)])
  if (meta.available_area != null) rows.push(['Available Space', units(meta.available_area)])
  if (meta.monthly_rental_cost_inr != null) {
    rows.push(['Monthly Rental', `${money(meta.monthly_rental_cost_inr)} / mo`])
  } else if (meta.rental_cost_inr_sqm_month != null) {
    rows.push(['Rental Rate', `${money(meta.rental_cost_inr_sqm_month)} / m² / mo`])
  }
  if (meta.land_cost_inr_sqm != null) {
    rows.push(['Land Price', `${money(meta.land_cost_inr_sqm)} / m²`])
  }
  if (meta.availability_status || meta.status) {
    rows.push(['Status', meta.availability_status || meta.status])
  }
  if (meta.ai_score != null || meta.overall_score != null) {
    rows.push(['AI Score', `${number(meta.ai_score ?? meta.overall_score)} / 100`])
  }
  if (meta.rating != null) {
    rows.push(['Google Rating', `★ ${meta.rating}`])
  }
  if (meta.distance_km != null) {
    rows.push(['Driving Route', `${meta.distance_km} km${meta.travel_time_min != null ? ` · ${meta.travel_time_min} min` : ''}`])
  } else if (meta.straight_line_km != null) {
    rows.push(['Straight-line', `${meta.straight_line_km} km (approx.)`])
  }
  if (meta.summary_note) {
    rows.push(['Notes', meta.summary_note])
  }

  wrap.innerHTML = `
    <div class="wm-info-head">
      <h3 class="wm-info-title">${escapeHtml(title)}</h3>
      <span class="wm-info-badge ${isDemo ? 'is-demo' : ''}">${escapeHtml(badgeText)}</span>
    </div>
    ${rows.length ? `<dl class="wm-info-grid">${rows.map(([k, v]) => `<dt>${escapeHtml(k)}</dt><dd>${escapeHtml(v)}</dd>`).join('')}</dl>` : ''}
    <div class="wm-info-actions"></div>
  `

  const actionsBar = wrap.querySelector('.wm-info-actions')
  const addBtn = (label, action, variant = '') => {
    const btn = document.createElement('button')
    btn.type = 'button'
    btn.className = `wm-info-btn ${variant}`
    btn.textContent = label
    btn.addEventListener('click', () => onAction?.(action, marker))
    actionsBar.appendChild(btn)
  }

  if (marker.allowDetails !== false && onAction) {
    addBtn('View Details', 'details')
  }
  if (marker.allowRoute !== false && onAction) {
    addBtn('View Route', 'route')
  }

  const gmapsLink = document.createElement('a')
  gmapsLink.className = 'wm-info-btn'
  gmapsLink.target = '_blank'
  gmapsLink.rel = 'noopener noreferrer'
  gmapsLink.textContent = 'Open in Google Maps'
  gmapsLink.href = openInGoogleMapsUrl({
    latitude: marker.lat,
    longitude: marker.lon,
    place_id: meta.google_place_id || meta.place_id,
    label: meta.address || title,
  })
  actionsBar.appendChild(gmapsLink)

  if (userRole === 'company' && (marker.category === 'warehouse' || marker.category === 'recommended' || marker.allowRequest)) {
    addBtn('Request Warehouse Service', 'request', 'primary')
  }

  return wrap
}

export default function WarehouseMap({
  className = '',
  ariaLabel = 'Warehouse Operations Google Map',
  markers = [],
  circles = [],
  polylines = [],
  polygons = [],
  fitPoints = [],
  focus = null,
  resetTrigger = 0,
  closePopupKey = 0,
  initialMapType = 'roadmap',
  userRole = '',
  selectedId = null,
  onSelectMarker,
  onAction,
  showLegend = true,
  legendCategories = ['warehouse', 'recommended', 'land', 'service', 'supplier', 'customer', 'selected'],
  emptyMessage = 'No mappable coordinates found for the current filters.',
  height = 400,
}) {
  const canvasRef = useRef(null)
  const mapRef = useRef(null)
  const gRef = useRef(null)
  const infoWindowRef = useRef(null)
  const overlaysRef = useRef([])
  const lastFitKeyRef = useRef('')

  const [mapType, setMapType] = useState(initialMapType)
  const [loading, setLoading] = useState(true)
  const [mapReady, setMapReady] = useState(0)
  const [mapError, setMapError] = useState('')

  const totalItems = markers.length + circles.length + polylines.length + polygons.length

  const computedFitKey = useMemo(() => {
    const pts = []
    markers.forEach(m => { if (m.lat != null && m.lon != null) pts.push(`${Number(m.lat).toFixed(3)},${Number(m.lon).toFixed(3)}`) })
    circles.forEach(c => { if (c.lat != null && c.lon != null) pts.push(`${Number(c.lat).toFixed(3)},${Number(c.lon).toFixed(3)}`) })
    polylines.forEach(p => { if (Array.isArray(p.positions) && p.positions.length) pts.push(`${p.id}:${p.positions.length}`) })
    fitPoints.forEach(([lat, lon]) => { if (lat != null && lon != null) pts.push(`${Number(lat).toFixed(2)},${Number(lon).toFixed(2)}`) })
    return `${resetTrigger}::${pts.slice(0, 24).join('|')}`
  }, [markers, circles, polylines, fitPoints, resetTrigger])

  useEffect(() => subscribeMapsAuthFailure(reason => {
    setMapError(reason)
    setLoading(false)
  }), [])

  useEffect(() => {
    let cancelled = false
    async function initMap() {
      if (!canvasRef.current) return
      if (!hasFrontendMapsKey()) {
        setMapError('Google Maps JavaScript API key (VITE_GOOGLE_MAPS_API_KEY) is not configured in Frontend/.env. Configure a restricted browser API key in Google Cloud Console to display interactive maps.')
        setLoading(false)
        return
      }
      setLoading(true)
      try {
        const { maps, marker } = await loadMapsLibraries(['maps', 'marker'])
        if (cancelled || !canvasRef.current) return
        gRef.current = { maps, marker }

        const mapId = getFrontendMapId()
        const opts = {
          center: DEFAULT_CENTER,
          zoom: DEFAULT_ZOOM,
          mapTypeId: initialMapType,
          streetViewControl: false,
          mapTypeControl: false,
          fullscreenControl: true,
          zoomControl: true,
        }
        if (mapId) {
          opts.mapId = mapId
        }
        const map = new maps.Map(canvasRef.current, opts)
        mapRef.current = map
        infoWindowRef.current = new maps.InfoWindow()
        setMapReady(n => n + 1)
        setMapError('')
      } catch (err) {
        if (!cancelled) {
          setMapError(err?.message || 'Unable to load Google Maps JavaScript API.')
        }
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    void initMap()
    return () => {
      cancelled = true
      overlaysRef.current.forEach(item => {
        if (item?.setMap) item.setMap(null)
        else if (item) item.map = null
      })
      overlaysRef.current = []
      infoWindowRef.current?.close?.()
      mapRef.current = null
    }
  }, [initialMapType])

  useEffect(() => {
    const map = mapRef.current
    if (map && typeof map.setMapTypeId === 'function') {
      map.setMapTypeId(mapType)
    }
  }, [mapType])

  useEffect(() => {
    const map = mapRef.current
    const g = gRef.current
    if (!map || !g?.maps) return

    // Clear previous overlays
    overlaysRef.current.forEach(item => {
      if (item?.setMap) item.setMap(null)
      else if (item) item.map = null
    })
    overlaysRef.current = []

    const { maps, marker: markerLib } = g
    const MarkerCtor = markerLib?.Marker || maps.Marker || window.google?.maps?.Marker
    const SizeCtor = window.google?.maps?.Size || maps.Size
    const PointCtor = window.google?.maps?.Point || maps.Point
    const mapId = getFrontendMapId()
    const canAdvanced = Boolean(mapId && markerLib?.AdvancedMarkerElement && markerLib?.PinElement)

    // 1. Polygons
    polygons.forEach(polyCfg => {
      const rings = geometryRings(polyCfg.geometry)
      if (!rings.length || !maps.Polygon) return
      const poly = new maps.Polygon({
        paths: rings,
        strokeColor: polyCfg.color || '#059669',
        strokeOpacity: 0.9,
        strokeWeight: polyCfg.weight || 2,
        fillColor: polyCfg.fillColor || polyCfg.color || '#059669',
        fillOpacity: polyCfg.fillOpacity ?? 0.14,
        map,
      })
      if (polyCfg.onClick || polyCfg.title) {
        poly.addListener?.('click', () => {
          polyCfg.onClick?.()
        })
      }
      overlaysRef.current.push(poly)
    })

    // 2. Polylines (Routes API + Road corridors)
    polylines.forEach(lineCfg => {
      if (!Array.isArray(lineCfg.positions) || lineCfg.positions.length < 2 || !maps.Polyline) return
      const path = lineCfg.positions
        .filter(([lat, lon]) => Number.isFinite(Number(lat)) && Number.isFinite(Number(lon)))
        .map(([lat, lon]) => ({ lat: Number(lat), lng: Number(lon) }))
      if (path.length < 2) return
      const line = new maps.Polyline({
        path,
        strokeColor: lineCfg.color || '#047857',
        strokeOpacity: lineCfg.opacity ?? 0.9,
        strokeWeight: lineCfg.weight || 4,
        geodesic: true,
        map,
      })
      if (lineCfg.onClick) {
        line.addListener?.('click', lineCfg.onClick)
      }
      overlaysRef.current.push(line)
    })

    // 3. Circles (Population bubbles, Radius ring with precise red center pointer, Customer clusters)
    circles.forEach(circCfg => {
      if (circCfg.lat == null || circCfg.lon == null) return
      const center = { lat: Number(circCfg.lat), lng: Number(circCfg.lon) }
      if (circCfg.metersRadius != null && maps.Circle) {
        const circle = new maps.Circle({
          center,
          radius: Number(circCfg.metersRadius),
          strokeColor: circCfg.color || '#2563eb',
          strokeOpacity: 0.75,
          strokeWeight: circCfg.weight || 2,
          fillColor: circCfg.fillColor || circCfg.color || '#2563eb',
          fillOpacity: circCfg.fillOpacity ?? 0.08,
          map,
        })
        overlaysRef.current.push(circle)

        if (circCfg.showCenterPin !== false) {
          const radiusKmLabel = `${(Number(circCfg.metersRadius) / 1000).toFixed(Number(circCfg.metersRadius) % 1000 === 0 ? 0 : 1)} km`
          const centerMarkerData = {
            id: `${circCfg.id || 'radius'}-center-pin`,
            lat: center.lat,
            lon: center.lng,
            title: circCfg.title || 'Selected Location',
            allowDetails: false,
            allowRoute: false,
            info: {
              source_badge: 'Center Pin',
              summary_note: `Search radius: ${radiusKmLabel}`,
              ...(circCfg.info || {}),
            },
          }
          let centerOverlay = null
          if (canAdvanced) {
            const pin = new markerLib.PinElement({
              background: '#ea4335',
              borderColor: '#b31412',
              glyphColor: '#ffffff',
              scale: 1.15,
            })
            centerOverlay = new markerLib.AdvancedMarkerElement({
              position: center,
              title: centerMarkerData.title,
              content: pin.element,
              zIndex: 350,
              map,
            })
            centerOverlay.addListener?.('gmp-click', () => {
              if (infoWindowRef.current) {
                infoWindowRef.current.setContent(buildInfoNode(centerMarkerData, { userRole, onAction }))
                infoWindowRef.current.open({ anchor: centerOverlay, map })
              }
            })
          } else if (MarkerCtor) {
            const iconCfg = pinSvg('#ea4335', '#b31412', true)
            centerOverlay = new MarkerCtor({
              position: center,
              title: centerMarkerData.title,
              icon: {
                url: iconCfg.url,
                scaledSize: SizeCtor ? new SizeCtor(iconCfg.width, iconCfg.height) : undefined,
                anchor: PointCtor ? new PointCtor(iconCfg.width / 2, iconCfg.height) : undefined,
              },
              zIndex: 350,
              map,
            })
            centerOverlay.addListener?.('click', () => {
              if (infoWindowRef.current) {
                infoWindowRef.current.setContent(buildInfoNode(centerMarkerData, { userRole, onAction }))
                infoWindowRef.current.open({ anchor: centerOverlay, map })
              }
            })
          }
          if (centerOverlay) overlaysRef.current.push(centerOverlay)
        }
        return
      }
      if (MarkerCtor) {
        const cm = new MarkerCtor({
          position: center,
          title: circCfg.title || '',
          icon: {
            path: maps.SymbolPath?.CIRCLE ?? 0,
            scale: circCfg.radius || 8,
            fillColor: circCfg.fillColor || '#0891b2',
            fillOpacity: circCfg.fillOpacity ?? 0.85,
            strokeColor: circCfg.color || '#ffffff',
            strokeWeight: circCfg.weight || 2,
          },
          map,
        })
        cm.addListener?.('click', () => {
          circCfg.onClick?.()
          if (circCfg.info && infoWindowRef.current) {
            infoWindowRef.current.setContent(buildInfoNode(circCfg, { userRole, onAction }))
            infoWindowRef.current.open({ anchor: cm, map })
          }
        })
        overlaysRef.current.push(cm)
      }
    })

    // 4. Markers (AdvancedMarkerElement when Map ID present, Marker fallback otherwise)
    let firstSelectedOverlay = null
    markers.forEach(m => {
      if (m.lat == null || m.lon == null) return
      const cat = MAP_CATEGORIES[m.category] || MAP_CATEGORIES.warehouse
      const isSelected = Boolean(m.selected || (selectedId != null && m.id === selectedId))
      const fill = isSelected ? MAP_CATEGORIES.selected.color : cat.color
      const border = isSelected ? MAP_CATEGORIES.selected.border : cat.border
      const pos = { lat: Number(m.lat), lng: Number(m.lon) }

      let overlay = null
      if (canAdvanced) {
        const pin = new markerLib.PinElement({
          background: fill,
          borderColor: border,
          glyphColor: '#ffffff',
          glyphText: cat.glyph,
          scale: isSelected ? 1.25 : 1,
        })
        overlay = new markerLib.AdvancedMarkerElement({
          position: pos,
          title: m.title || '',
          content: pin.element,
          map,
        })
        overlay.addListener?.('gmp-click', () => {
          onSelectMarker?.(m)
          m.onClick?.()
          if (infoWindowRef.current) {
            infoWindowRef.current.setContent(buildInfoNode(m, { userRole, onAction }))
            infoWindowRef.current.open({ anchor: overlay, map })
          }
        })
      } else if (MarkerCtor) {
        const iconCfg = pinSvg(fill, border, isSelected)
        overlay = new MarkerCtor({
          position: pos,
          title: m.title || '',
          icon: {
            url: iconCfg.url,
            scaledSize: SizeCtor ? new SizeCtor(iconCfg.width, iconCfg.height) : undefined,
            anchor: PointCtor ? new PointCtor(iconCfg.width / 2, iconCfg.height) : undefined,
          },
          zIndex: isSelected ? 250 : 20,
          map,
        })
        overlay.addListener?.('click', () => {
          onSelectMarker?.(m)
          m.onClick?.()
          if (infoWindowRef.current) {
            infoWindowRef.current.setContent(buildInfoNode(m, { userRole, onAction }))
            infoWindowRef.current.open({ anchor: overlay, map })
          }
        })
      }
      if (overlay) {
        overlaysRef.current.push(overlay)
        if (isSelected) firstSelectedOverlay = { overlay, marker: m }
      }
    })

    if (firstSelectedOverlay && firstSelectedOverlay.marker?.openInfoOnSelect && infoWindowRef.current) {
      infoWindowRef.current.setContent(buildInfoNode(firstSelectedOverlay.marker, { userRole, onAction }))
      infoWindowRef.current.open({ anchor: firstSelectedOverlay.overlay, map })
    }

    // 5. Auto fit bounds when marker/route geometry changes or reset requested
    if (computedFitKey !== lastFitKeyRef.current && maps.LatLngBounds) {
      lastFitKeyRef.current = computedFitKey
      const bounds = new maps.LatLngBounds()
      let count = 0
      const addPt = (lat, lon) => {
        const a = Number(lat)
        const b = Number(lon)
        if (Number.isFinite(a) && Number.isFinite(b)) {
          bounds.extend({ lat: a, lng: b })
          count += 1
        }
      }
      markers.forEach(m => addPt(m.lat, m.lon))
      circles.forEach(c => addPt(c.lat, c.lon))
      polylines.forEach(p => (p.positions || []).forEach(([lat, lon]) => addPt(lat, lon)))
      fitPoints.forEach(([lat, lon]) => addPt(lat, lon))

      if (count === 1 && typeof map.setCenter === 'function') {
        const pt = markers[0] || circles[0]
        if (pt) {
          map.setCenter({ lat: Number(pt.lat), lng: Number(pt.lon) })
          map.setZoom?.(12)
        }
      } else if (count > 1 && typeof map.fitBounds === 'function') {
        map.fitBounds(bounds, 48)
      }
    }
  }, [mapReady, markers, circles, polylines, polygons, fitPoints, computedFitKey, selectedId, userRole, onSelectMarker, onAction])

  useEffect(() => {
    infoWindowRef.current?.close?.()
  }, [closePopupKey])

  useEffect(() => {
    const map = mapRef.current
    if (!map || !focus || focus.lat == null || focus.lon == null) return
    map.panTo?.({ lat: Number(focus.lat), lng: Number(focus.lon) })
    if (focus.zoom != null) map.setZoom?.(focus.zoom)
  }, [focus])

  function handleFitAll() {
    lastFitKeyRef.current = ''
    const map = mapRef.current
    const g = gRef.current
    if (!map || !g?.maps?.LatLngBounds) return
    const bounds = new g.maps.LatLngBounds()
    let count = 0
    markers.forEach(m => {
      if (m.lat != null && m.lon != null) {
        bounds.extend({ lat: Number(m.lat), lng: Number(m.lon) })
        count += 1
      }
    })
    if (count > 1) map.fitBounds?.(bounds, 48)
    else if (count === 1) {
      map.setCenter?.({ lat: Number(markers[0].lat), lng: Number(markers[0].lon) })
      map.setZoom?.(12)
    }
  }

  return (
    <div className={`wm-shell ${className}`} aria-label={ariaLabel}>
      <div className="wm-toolbar">
        <span className="wm-brand-badge">
          <Globe size={13} aria-hidden="true" />
          Google Maps Platform
        </span>
        <div className="wm-controls">
          <div className="wm-type-group" role="group" aria-label="Map view style">
            <Layers size={13} aria-hidden="true" style={{ marginLeft: 5, color: '#64748b' }} />
            <button
              type="button"
              className={mapType === 'roadmap' ? 'active' : ''}
              aria-pressed={mapType === 'roadmap'}
              onClick={() => setMapType('roadmap')}
            >
              Roadmap
            </button>
            <button
              type="button"
              className={mapType === 'satellite' ? 'active' : ''}
              aria-pressed={mapType === 'satellite'}
              onClick={() => setMapType('satellite')}
            >
              Satellite
            </button>
          </div>
          <button type="button" className="wm-fit-btn" onClick={handleFitAll}>
            <LocateFixed size={14} aria-hidden="true" />
            Fit bounds
          </button>
        </div>
      </div>

      <div className="wm-canvas-wrap" style={{ minHeight: height }}>
        <div ref={canvasRef} className="wm-canvas" style={{ minHeight: height }} />

        {loading && (
          <div className="wm-overlay" role="status">
            <Loader2 size={24} className="spin" aria-hidden="true" />
            <p>Loading Google Maps JavaScript API…</p>
          </div>
        )}

        {!loading && mapError && (
          <div className="wm-overlay is-error" role="alert">
            <AlertTriangle size={24} aria-hidden="true" />
            <strong>Google Maps Unavailable</strong>
            <p>{mapError}</p>
            <small>Database tables, analytics charts, and routing forms below remain fully accessible.</small>
          </div>
        )}

        {!loading && !mapError && totalItems === 0 && (
          <div className="wm-overlay" role="status">
            <MapPin size={24} aria-hidden="true" />
            <p>{emptyMessage}</p>
          </div>
        )}
      </div>

      {showLegend && legendCategories.length > 0 && (
        <div className="wm-legend" aria-label="Map marker legend">
          {legendCategories.map(key => {
            const cat = MAP_CATEGORIES[key]
            if (!cat) return null
            return (
              <span key={key} className="wm-legend-item">
                <span className="wm-swatch" style={{ backgroundColor: cat.color, borderColor: cat.border }} />
                {cat.label}
              </span>
            )
          })}
        </div>
      )}

      <div className="wm-attribution">
        <span>Map data © Google Maps Platform · {markers.length} mapped markers</span>
        {polylines.length > 0 && <span>Routes powered by Google Routes API (passenger road estimates)</span>}
      </div>
    </div>
  )
}
