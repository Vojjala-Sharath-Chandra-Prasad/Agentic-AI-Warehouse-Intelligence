import api from './api'
const path = '/warehouse/population-analysis'

export async function loadPopulation(signal) {
  const { data } = await api.get(path, { signal })
  return populationView(data.layers, data.population_analysis)
}

export async function runPopulation(radius, revision) {
  const { data } = await api.post(path, { radius_km: radius, source_revision: revision }, { timeout: 45000 })
  return populationView(data.layers, data.population_analysis)
}

const hasText = value => typeof value === 'string' && value.trim().length > 0
const positioned = row => Number.isInteger(row?.id) &&
  Number.isFinite(row.latitude) && Math.abs(row.latitude) <= 90 &&
  Number.isFinite(row.longitude) && Math.abs(row.longitude) <= 180
const validScore = score => score === null || (Number.isFinite(score) && score >= 0 && score <= 100)
const validTime = value => hasText(value) && Number.isFinite(Date.parse(value))
const validPolygon = rings => Array.isArray(rings) && rings.length > 0 && rings.every(ring =>
  Array.isArray(ring) && ring.length >= 4 && ring.every(point =>
    Array.isArray(point) && Number.isFinite(point[0]) && Math.abs(point[0]) <= 180 &&
    Number.isFinite(point[1]) && Math.abs(point[1]) <= 90) &&
  ring[0][0] === ring.at(-1)[0] && ring[0][1] === ring.at(-1)[1])

export function populationView(layers, analysis) {
  const { population, geographic } = layers ?? {}
  if (!Array.isArray(population) || !Array.isArray(geographic) ||
      !population.every(p => positioned(p) && hasText(p.area_name) && hasText(p.city) &&
        Number.isInteger(p.population) && p.population >= 0 && Number.isFinite(p.density_per_km2) && p.density_per_km2 >= 0) ||
      !geographic.every(g => positioned(g) && hasText(g.region_name) && hasText(g.city))) {
    throw new Error('Invalid population layers')
  }
  const candidates = geographic.filter(g => g.region_type === 'Candidate location')
  const boundaries = geographic.filter(g => ['Polygon', 'MultiPolygon'].includes(g.geometry?.type))
  for (const { geometry } of boundaries) {
    const polygons = geometry.type === 'Polygon' ? [geometry.coordinates] : geometry.coordinates
    if (!Array.isArray(polygons) || !polygons.length || !polygons.every(validPolygon)) {
      throw new Error('Invalid geographic boundary')
    }
  }
  const bySite = new Map(candidates.map(site => [site.id, site]))
  const byRegion = new Map(population.map(p => [p.id, []]))
  if (byRegion.size !== population.length || new Set(geographic.map(g => g.id)).size !== geographic.length) {
    throw new Error('Duplicate map record')
  }
  if (!analysis || !/^[a-f0-9]{64}$/.test(analysis.source_revision) ||
      !Number.isInteger(analysis.radius_km) || analysis.radius_km < 1 || analysis.radius_km > 200 ||
      !Number.isInteger(analysis.resolution) || typeof analysis.current !== 'boolean' ||
      !Array.isArray(analysis.sites) || !analysis.sites.every(site => bySite.has(site?.candidate_id) &&
        validScore(site.population_score) && hasText(site.h3_cell) && Array.isArray(site.region_ids) &&
        site.region_ids.every(id => byRegion.has(id)) && Number.isInteger(site.covered_cells) &&
        (site.covered_population === null || Number.isInteger(site.covered_population)))) {
    throw new Error('Invalid coverage response')
  }
  const seen = new Set()
  if (!hasText(analysis.status) || !hasText(analysis.processing_status) ||
      !Number.isInteger(analysis.analyzed_regions) || analysis.analyzed_regions < 0 ||
      analysis.analyzed_regions > population.length ||
      (analysis.last_analysis_at != null && !validTime(analysis.last_analysis_at)) ||
      !Array.isArray(analysis.errors) || !analysis.errors.every(hasText) ||
      !Array.isArray(analysis.history) || !analysis.history.every(run =>
        hasText(run?.status) && Number.isInteger(run.region_count) && run.region_count >= 0 && validTime(run.analyzed_at)) ||
      !Array.isArray(analysis.results)) throw new Error('Invalid analysis summary')

  for (const result of analysis.results) {
    const group = byRegion.get(result?.region_id)
    if (!group || !hasText(result.status) || !validScore(result.population_score) ||
        (result.candidate_id != null && !bySite.has(result.candidate_id)) ||
        seen.has(result.region_id + ':' + result.candidate_id)) {
      throw new Error('Invalid population result')
    }
    seen.add(result.region_id + ':' + result.candidate_id)
    group.push(result)
  }

  // Never infer a site association from a city, distance or demand index.
  const rows = population.flatMap(region => {
    const group = byRegion.get(region.id)
    return (group.length ? group : [null]).map(result => ({
      ...region,
      key: region.id + ':' + (result?.candidate_id ?? 'area'),
      site: bySite.get(result?.candidate_id),
      score: result?.population_score ?? null,
      status: result?.status ?? (analysis.sites.length ? 'Outside radius' : 'Unscored'),
    }))
  })
  const firstBySite = new Map()
  for (const row of rows) {
    if (row.site && !firstBySite.has(row.site.id)) firstBySite.set(row.site.id, row)
  }
  const sites = analysis.sites.map(site => ({ ...site, candidate: bySite.get(site.candidate_id) }))
  return { population, candidates, boundaries, rows, firstBySite, analysis, sites }
}
