// Synthetic Chennai planning areas, simplified boundaries and illustrative results.

const examples = [
  ['Ambattur', 460000, 9100, 13.116, 80.154, 'Ambattur Industrial Estate', 92],
  ['Avadi', 385000, 6200, 13.121, 80.096, 'Avadi West', 84],
  ['Porur', 310000, 10800, 13.037, 80.157, 'Porur Junction', 88],
  ['Poonamallee', 168000, 3700, 13.049, 80.087, 'Bypass Road', 72],
  ['Madhavaram', 342000, 7400, 13.153, 80.232, 'Truck Terminal', 80],
  ['Red Hills', 145000, 2850, 13.195, 80.184, 'GNT Road', null],
]

const population = examples.map(([area_name, count, density_per_km2, latitude, longitude], id) =>
  ({ id, area_name, population: count, density_per_km2, latitude, longitude, city: 'Chennai' }))

const geographic = population.map(({ id, latitude: y, longitude: x }) => ({
  id: id + 100, region_name: examples[id][5], city: 'Chennai', region_type: 'Candidate location',
  latitude: y + 0.009, longitude: x + 0.014,
  geometry: { type: 'Polygon', coordinates: [[
    [x - 0.024, y + 0.009], [x - 0.01, y + 0.025], [x + 0.022, y + 0.017],
    [x + 0.026, y - 0.01], [x - 0.006, y - 0.024], [x - 0.021, y - 0.016],
    [x - 0.024, y + 0.009],
  ]] },
}))

export const idle = {
  source_revision: '0'.repeat(64), resolution: 8, current: false, radius_km: 30, sites: [],
  status: 'Ready', processing_status: 'Not run', analyzed_regions: 0, history: [], errors: [], results: [],
}

export const fixture = { layers: { population, geographic }, population_analysis: {
  ...idle, current: true,
  status: 'Online', processing_status: 'In progress', analyzed_regions: 5,
  last_analysis_at: '2026-12-16T09:00:00Z', errors: [],
  results: examples.map((item, index) => ({
    region_id: index, candidate_id: index + 100, population_score: item[6],
    status: item[6] == null ? 'Processing' : 'Completed',
  })),
  history: [
    { id: 2, radius_km: 30, resolution: 8, analyzed_at: '2026-12-16T09:00:00Z', region_count: 5, status: 'Completed' },
    { id: 1, radius_km: 30, resolution: 8, analyzed_at: '2026-12-15T05:45:00Z', region_count: 4, status: 'Completed' },
  ],
} }
