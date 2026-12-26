import api from './api'

export const GOOGLE_MAPS_ATTR = 'Map data © Google Maps Platform'

export const DEFAULT_MAP_STATUS = {
  google_maps_enabled: false,
  provider: 'google_maps',
  services: {
    maps_javascript_api: true,
    places_api_new: false,
    routes_api: false,
  },
  attribution: GOOGLE_MAPS_ATTR,
}

export const geoApi = {
  async status(signal) {
    const { data } = await api.get('/geo/status', { signal })
    return data && data.provider === 'google_maps' ? data : DEFAULT_MAP_STATUS
  },
  async geocode(address, signal) {
    const { data } = await api.get('/geo/geocode', { params: { address }, signal })
    return data
  },
  async nearbyPlaces({ query = 'warehouse logistics park', lat, lon, radius_m = 20000, max_results = 8 }, signal) {
    const params = { query, radius_m, max_results }
    if (lat != null && lon != null) {
      params.lat = lat
      params.lon = lon
    }
    const { data } = await api.get('/geo/places/nearby', { params, signal })
    return data
  },
  async computeRoute({ origin_lat, origin_lon, dest_lat, dest_lon }, signal) {
    const { data } = await api.post('/geo/routes/compute', {
      origin_lat,
      origin_lon,
      dest_lat,
      dest_lon,
    }, { signal })
    return data
  },
}
