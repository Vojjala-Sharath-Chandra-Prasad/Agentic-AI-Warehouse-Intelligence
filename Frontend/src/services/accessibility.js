import api from './api'

const path = '/warehouse/accessibility-analysis'

const hasText = value => typeof value === 'string' && value.trim().length > 0
const num = value => typeof value === 'number' && Number.isFinite(value) && value >= 0
const optNum = value => value === null || num(value)
const validLatLon = (lat, lon) =>
  typeof lat === 'number' && Number.isFinite(lat) && Math.abs(lat) <= 90 &&
  typeof lon === 'number' && Number.isFinite(lon) && Math.abs(lon) <= 180

export async function loadAccessibility(maxTimeMin = 120, signal) {
  const { data } = await api.get(path, {
    params: { max_time_min: String(maxTimeMin) },
    signal,
  })
  return validateAccessibility(data)
}

export function validateAccessibility(data) {
  const { layers, sites, routes } = data ?? {}
  if (!data || !['Ready', 'Partial', 'Needs data'].includes(data.status) ||
      (data.reason !== null && !hasText(data.reason)) ||
      !Number.isInteger(data.max_time_min) || !hasText(data.method) ||
      !layers || !Array.isArray(layers.candidates) || !Array.isArray(layers.boundaries) ||
      !Array.isArray(layers.customers) || !Array.isArray(layers.roads) ||
      !Array.isArray(sites) || !Array.isArray(routes)) {
    throw new Error('Invalid accessibility response')
  }
  if (!layers.candidates.every(c => Number.isInteger(c?.id) && hasText(c.region_name) && validLatLon(c.latitude, c.longitude)) ||
      !layers.customers.every(c => Number.isInteger(c?.id) && hasText(c.customer_name) && validLatLon(c.latitude, c.longitude)) ||
      !layers.roads.every(r => Number.isInteger(r?.id) && hasText(r.road_name) &&
        ['major', 'secondary'].includes(r.classification) &&
        validLatLon(r.start_lat, r.start_lon) && validLatLon(r.end_lat, r.end_lon))) {
    throw new Error('Invalid accessibility layers')
  }
  if (!sites.every(s => Number.isInteger(s?.candidate_id) && hasText(s.candidate_name) &&
      validLatLon(s.latitude, s.longitude) && hasText(s.status) &&
      optNum(s.highway_connectivity_score) && optNum(s.avg_distance_km) &&
      optNum(s.avg_travel_time_min) && optNum(s.coverage_pct) && optNum(s.accessibility_score) &&
      (s.nearest_highway === null || (hasText(s.nearest_highway?.road_name) && num(s.nearest_highway.distance_km))))) {
    throw new Error('Invalid candidate accessibility metrics')
  }
  if (!routes.every(r => Number.isInteger(r?.candidate_id) && Number.isInteger(r?.customer_id) &&
      num(r.distance_km) && num(r.travel_time_min) && typeof r.within_threshold === 'boolean' &&
      Array.isArray(r.path) && r.path.length >= 2 && r.path.every(pt => Array.isArray(pt) && validLatLon(pt[0], pt[1])))) {
    throw new Error('Invalid accessibility routes')
  }
  return data
}
