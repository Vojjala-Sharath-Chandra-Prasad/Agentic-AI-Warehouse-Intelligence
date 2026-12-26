import { importLibrary, setOptions } from '@googlemaps/js-api-loader'

let configured = false
let authFailureReason = ''
const authListeners = new Set()

if (typeof window !== 'undefined') {
  const prevFailure = window.gm_authFailure
  window.gm_authFailure = () => {
    authFailureReason =
      'Google Maps JavaScript API authentication failed. Verify your browser API key, HTTP referrer restrictions, and enabled APIs in Google Cloud Console.'
    authListeners.forEach(fn => fn(authFailureReason))
    if (typeof prevFailure === 'function') prevFailure()
  }
}

export function getFrontendMapsKey() {
  return String(import.meta.env.VITE_GOOGLE_MAPS_API_KEY || '').trim()
}

export function getFrontendMapId() {
  return String(import.meta.env.VITE_GOOGLE_MAPS_MAP_ID || '').trim()
}

export function hasFrontendMapsKey() {
  if (typeof window !== 'undefined' && typeof window.google?.maps?.importLibrary === 'function') {
    return true
  }
  return Boolean(getFrontendMapsKey())
}

export function subscribeMapsAuthFailure(listener) {
  authListeners.add(listener)
  if (authFailureReason) listener(authFailureReason)
  return () => authListeners.delete(listener)
}

export function getMapsAuthFailure() {
  return authFailureReason
}

export async function loadMapsLibraries(libraries = ['maps', 'marker']) {
  if (authFailureReason) {
    const err = new Error(authFailureReason)
    err.code = 'MAPS_AUTH_FAILURE'
    throw err
  }

  // Support deterministic E2E test stubs injected via window.google.maps.importLibrary
  if (typeof window !== 'undefined' && typeof window.google?.maps?.importLibrary === 'function') {
    const loaded = {}
    for (const lib of libraries) {
      loaded[lib] = await window.google.maps.importLibrary(lib)
    }
    return loaded
  }

  const key = getFrontendMapsKey()
  if (!key) {
    const err = new Error(
      'Google Maps JavaScript API key (VITE_GOOGLE_MAPS_API_KEY) is not configured in Frontend/.env.'
    )
    err.code = 'MISSING_API_KEY'
    throw err
  }

  if (!configured) {
    const opts = {
      key,
      v: 'weekly',
    }
    const mapId = getFrontendMapId()
    if (mapId) {
      opts.mapIds = [mapId]
    }
    setOptions(opts)
    configured = true
  }

  const loaded = {}
  for (const lib of libraries) {
    loaded[lib] = await importLibrary(lib)
  }
  return loaded
}
