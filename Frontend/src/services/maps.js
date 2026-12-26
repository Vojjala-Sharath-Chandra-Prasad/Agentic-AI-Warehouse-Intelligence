import api from './api'

export const MAP_CATEGORIES = {
  warehouse: {
    key: 'warehouse',
    label: 'Existing warehouse',
    color: '#2563eb',
    border: '#1e40af',
    glyph: 'W',
  },
  recommended: {
    key: 'recommended',
    label: 'Recommended warehouse location',
    color: '#16a34a',
    border: '#15803d',
    glyph: 'R',
  },
  land: {
    key: 'land',
    label: 'Land and rental property',
    color: '#ea580c',
    border: '#9a3412',
    glyph: 'L',
  },
  service: {
    key: 'service',
    label: 'Logistics service',
    color: '#7c3aed',
    border: '#5b21b6',
    glyph: 'S',
  },
  nearby_red: {
    key: 'nearby_red',
    label: 'Nearby warehouse / place',
    color: '#ea4335',
    border: '#ffffff',
    glyph: '●',
  },
  supplier: {
    key: 'supplier',
    label: 'Supplier location',
    color: '#eab308',
    border: '#a16207',
    glyph: 'P',
  },
  customer: {
    key: 'customer',
    label: 'Customer demand location',
    color: '#dc2626',
    border: '#991b1b',
    glyph: 'C',
  },
  selected: {
    key: 'selected',
    label: 'Selected location',
    color: '#0f172a',
    border: '#f59e0b',
    glyph: '*',
  },
}

export const SERVICE_CATEGORY_OPTIONS = [
  'All Categories',
  'Warehouses',
  'Logistics companies',
  'Transportation services',
  'Cold storage facilities',
  'Industrial facilities',
  'Truck parking facilities',
  'Distribution centers',
  'Fuel stations',
]

export const SEARCH_RADII_KM = [5, 10, 25, 50]

export function openInGoogleMapsUrl({ latitude, longitude, place_id, label } = {}) {
  if (latitude != null && longitude != null) {
    const base = `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${latitude},${longitude}`)}`
    return place_id ? `${base}&query_place_id=${encodeURIComponent(place_id)}` : base
  }
  if (label) {
    return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(label)}`
  }
  return 'https://www.google.com/maps'
}

export const mapsApi = {
  async warehouses(params = {}, signal) {
    const { data } = await api.get('/maps/warehouses', { params, signal })
    return data
  },
  async properties(params = {}, signal) {
    const { data } = await api.get('/maps/properties', { params, signal })
    return data
  },
  async services(signal) {
    const { data } = await api.get('/maps/services', { signal })
    return data
  },
  async createService(payload) {
    const { data } = await api.post('/maps/services', payload)
    return data
  },
  async searchPlaces(payload, signal) {
    const { data } = await api.post('/maps/places/search', payload, { signal })
    return data
  },
  async placeDetails(placeId, sessionToken, signal) {
    const params = sessionToken ? { sessionToken } : undefined
    const { data } = await api.get(`/maps/places/details/${encodeURIComponent(placeId)}`, { params, signal })
    return data
  },
  async discoverNearby(payload, signal) {
    const { data } = await api.post('/maps/nearby', payload, { signal })
    return data
  },
  async computeRoute(payload, signal) {
    const { data } = await api.post('/maps/routes', payload, { signal })
    return data
  },
  async computeRouteMatrix(payload, signal) {
    const { data } = await api.post('/maps/route-matrix', payload, { signal })
    return data
  },
  async recommendations(signal) {
    const { data } = await api.get('/maps/recommendations', { signal })
    return data
  },
  async usage(signal) {
    const { data } = await api.get('/maps/usage', { signal })
    return data
  },
}
