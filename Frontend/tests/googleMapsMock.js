/**
 * Deterministic Google Maps JavaScript API & Places API (New) stub for Playwright tests.
 * Renders real DOM elements under `.wm-canvas` with the exact test attributes so interactive
 * markers, InfoWindows, polylines, polygons, circles, and Places Autocomplete can be tested offline.
 */
export async function injectGoogleMapsStub(page, { places = [] } = {}) {
  await page.addInitScript(({ initialPlaces }) => {
    function ensureHost(mapEl) {
      let host = mapEl.querySelector('[data-testid="gm-mock-canvas"]')
      if (!host) {
        mapEl.innerHTML = ''
        host = document.createElement('div')
        host.setAttribute('data-testid', 'gm-mock-canvas')
        host.style.cssText = 'position:relative;width:100%;height:100%;min-height:220px;background:#eef5f0;overflow:hidden;'
        const infoSlot = document.createElement('div')
        infoSlot.className = 'gm-mock-infowindow'
        infoSlot.style.cssText = 'position:absolute;right:12px;top:12px;background:#fff;border:1px solid #cbd5e1;border-radius:10px;padding:10px;z-index:20;max-width:320px;box-shadow:0 6px 18px rgba(0,0,0,0.12);display:none;'
        const markersWrap = document.createElement('div')
        markersWrap.className = 'gm-mock-markers'
        markersWrap.style.cssText = 'display:flex;flex-wrap:wrap;gap:6px;padding:12px;'
        const shapesSvg = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
        shapesSvg.setAttribute('viewBox', '0 0 100 100')
        shapesSvg.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;pointer-events:none;'
        host.appendChild(shapesSvg)
        host.appendChild(markersWrap)
        host.appendChild(infoSlot)
        mapEl.appendChild(host)
      }
      return host
    }

    class MockMap {
      constructor(el, opts = {}) {
        this.el = el
        this.zoom = opts.zoom || 5
        this.center = opts.center || { lat: 20.59, lng: 78.96 }
        this.mapTypeId = opts.mapTypeId || 'roadmap'
        this.host = ensureHost(el)
        this.host.setAttribute('data-map-type', this.mapTypeId)
        this.host.setAttribute('data-zoom', String(this.zoom))
      }
      setMapTypeId(next) {
        this.mapTypeId = next
        this.host.setAttribute('data-map-type', next)
      }
      setZoom(z) {
        this.zoom = z
        this.host.setAttribute('data-zoom', String(z))
      }
      getZoom() {
        return this.zoom
      }
      setCenter(c) {
        this.center = c
      }
      panTo(c) {
        this.center = c
      }
      fitBounds() {}
    }

    class MockInfoWindow {
      constructor() {
        this.content = null
      }
      setContent(nodeOrHtml) {
        this.content = nodeOrHtml
      }
      open({ map } = {}) {
        const slot = map?.host?.querySelector('.gm-mock-infowindow') || document.querySelector('.gm-mock-infowindow')
        if (!slot) return
        slot.innerHTML = ''
        const closeBtn = document.createElement('button')
        closeBtn.type = 'button'
        closeBtn.className = 'gm-mock-close'
        closeBtn.setAttribute('aria-label', 'Close')
        closeBtn.textContent = '×'
        closeBtn.style.cssText = 'position:absolute;top:4px;right:6px;border:0;background:transparent;font-size:16px;cursor:pointer;'
        closeBtn.addEventListener('click', () => this.close())
        slot.appendChild(closeBtn)
        if (typeof this.content === 'string') {
          const d = document.createElement('div')
          d.innerHTML = this.content
          slot.appendChild(d)
        } else if (this.content) {
          slot.appendChild(this.content)
        }
        slot.style.display = 'block'
      }
      close() {
        document.querySelectorAll('.gm-mock-infowindow').forEach(slot => {
          slot.style.display = 'none'
          slot.innerHTML = ''
        })
      }
    }

    class MockMarker {
      constructor(opts = {}) {
        this.opts = opts
        this.listeners = {}
        this.btn = null
        if (opts.map) this.setMap(opts.map)
      }
      addListener(ev, fn) {
        this.listeners[ev] = fn
      }
      setMap(map) {
        if (!map) {
          this.btn?.remove()
          return
        }
        const wrap = map.host.querySelector('.gm-mock-markers')
        const btn = document.createElement('button')
        btn.type = 'button'
        const isCircle = this.opts.icon?.path != null
        btn.setAttribute('data-testid', isCircle ? 'gm-circle-marker' : 'gm-marker')
        if (isCircle && this.opts.icon.fillColor) {
          btn.setAttribute('data-fill-color', this.opts.icon.fillColor)
        }
        btn.title = this.opts.title || 'Marker'
        btn.textContent = this.opts.title || 'Pin'
        btn.style.cssText = 'padding:5px 9px;border-radius:999px;border:1px solid #0f766e;background:#fff;font-size:12px;font-weight:600;cursor:pointer;'
        btn.addEventListener('click', () => this.listeners.click?.())
        wrap.appendChild(btn)
        this.btn = btn
      }
    }

    class MockPolyline {
      constructor(opts = {}) {
        this.opts = opts
        this.el = null
        if (opts.map) this.setMap(opts.map)
      }
      addListener() {}
      setMap(map) {
        if (!map) {
          this.el?.remove()
          return
        }
        const svg = map.host.querySelector('svg')
        const line = document.createElementNS('http://www.w3.org/2000/svg', 'polyline')
        line.setAttribute('data-testid', 'gm-polyline')
        line.setAttribute('stroke', this.opts.strokeColor || '#047857')
        line.setAttribute('fill', 'none')
        line.setAttribute('points', '10,80 50,40 90,20')
        svg.appendChild(line)
        this.el = line
      }
    }

    class MockPolygon {
      constructor(opts = {}) {
        this.opts = opts
        this.el = null
        if (opts.map) this.setMap(opts.map)
      }
      addListener() {}
      setMap(map) {
        if (!map) {
          this.el?.remove()
          return
        }
        const svg = map.host.querySelector('svg')
        const poly = document.createElementNS('http://www.w3.org/2000/svg', 'polygon')
        poly.setAttribute('data-testid', 'gm-polygon')
        poly.setAttribute('stroke', this.opts.strokeColor || '#059669')
        poly.setAttribute('points', '20,20 80,20 80,80 20,80')
        svg.appendChild(poly)
        this.el = poly
      }
    }

    class MockCircle {
      constructor(opts = {}) {
        this.opts = opts
        this.el = null
        if (opts.map) this.setMap(opts.map)
      }
      setMap(map) {
        if (!map) {
          this.el?.remove()
          return
        }
        const svg = map.host.querySelector('svg')
        const c = document.createElementNS('http://www.w3.org/2000/svg', 'circle')
        c.setAttribute('data-testid', 'gm-circle')
        c.setAttribute('cx', '50')
        c.setAttribute('cy', '50')
        c.setAttribute('r', '25')
        c.setAttribute('stroke', this.opts.strokeColor || '#2563eb')
        c.setAttribute('fill', 'none')
        svg.appendChild(c)
        this.el = c
      }
    }

    class MockBounds {
      extend() {}
    }

    class MockToken {}

    window.google = {
      maps: {
        async importLibrary(name) {
          if (name === 'maps') {
            return {
              Map: MockMap,
              Marker: MockMarker,
              Polyline: MockPolyline,
              Polygon: MockPolygon,
              Circle: MockCircle,
              InfoWindow: MockInfoWindow,
              LatLngBounds: MockBounds,
              SymbolPath: { CIRCLE: 0 },
            }
          }
          if (name === 'marker') {
            return {}
          }
          if (name === 'places') {
            return {
              AutocompleteSessionToken: MockToken,
              AutocompleteSuggestion: {
                async fetchAutocompleteSuggestions() {
                  return {
                    suggestions: (initialPlaces || []).map(p => ({
                      placePrediction: {
                        placeId: p.place_id,
                        mainText: { text: p.name },
                        secondaryText: { text: p.address },
                        toPlace() {
                          return {
                            id: p.place_id,
                            displayName: p.name,
                            formattedAddress: p.address,
                            location: { lat: () => p.latitude, lng: () => p.longitude },
                            addressComponents: [
                              { longText: p.city || 'Hyderabad', types: ['locality'] },
                              { longText: p.state || 'Telangana', types: ['administrative_area_level_1'] },
                              { longText: p.postal_code || '501218', types: ['postal_code'] },
                              { longText: 'India', types: ['country'] },
                            ],
                            async fetchFields() {},
                          }
                        },
                      },
                    })),
                  }
                },
              },
            }
          }
          return {}
        },
      },
    }
  }, { initialPlaces: places })
}
