import api from './api'

const hasText = v => typeof v === 'string' && v.trim().length > 0
const num = v => typeof v === 'number' && Number.isFinite(v) && v >= 0
const optNum = v => v === null || num(v)
const optCoord = (lat, lon) =>
  (lat === null && lon === null) ||
  (typeof lat === 'number' && Number.isFinite(lat) && Math.abs(lat) <= 90 &&
   typeof lon === 'number' && Number.isFinite(lon) && Math.abs(lon) <= 180)

export const DEFAULT_WEIGHTS = {
  population: 25,
  demand: 30,
  accessibility: 20,
  cost: 15,
  land_suitability: 10,
}

export function validateCoordinatorRun(run) {
  if (!run || !Number.isInteger(run.id) || !Number.isInteger(run.provider_id) ||
      !['Completed', 'Partial', 'Needs data', 'Failed'].includes(run.status) ||
      !run.weights || !Array.isArray(run.agent_statuses) || !Array.isArray(run.recommendations) ||
      !run.summary) {
    throw new Error('Invalid coordinator run response')
  }
  const w = run.weights
  const weightSum = w.population + w.demand + w.accessibility + w.cost + w.land_suitability
  if (![w.population, w.demand, w.accessibility, w.cost, w.land_suitability].every(Number.isInteger) || weightSum !== 100) {
    throw new Error('Invalid coordinator weights')
  }
  if (!run.agent_statuses.every(a => hasText(a?.key) && hasText(a.name) &&
      ['Pending', 'Running', 'Completed', 'Failed'].includes(a.status) && hasText(a.summary))) {
    throw new Error('Invalid agent execution statuses')
  }
  if (!run.recommendations.every(r => Number.isInteger(r?.rank) && Number.isInteger(r.candidate_id) &&
      hasText(r.location_name) && hasText(r.city) && optCoord(r.latitude, r.longitude) &&
      optNum(r.population_score) && optNum(r.demand_score) && optNum(r.accessibility_score) &&
      optNum(r.cost_score) && optNum(r.land_suitability_score) && num(r.overall_score) &&
      r.explanation && hasText(r.explanation.why_recommended) &&
      Array.isArray(r.explanation.advantages) && Array.isArray(r.explanation.limitations) &&
      typeof r.explanation.ai_powered === 'boolean')) {
    throw new Error('Invalid coordinator recommendations')
  }
  return run
}

export const coordinatorApi = {
  async listRuns(signal) {
    const { data } = await api.get('/company/coordinator/runs', { signal })
    if (!data || !Array.isArray(data.runs)) throw new Error('Invalid runs list')
    return {
      default_weights: data.default_weights || DEFAULT_WEIGHTS,
      runs: data.runs.map(validateCoordinatorRun),
    }
  },
  async getRun(runId, signal) {
    const { data } = await api.get(`/company/coordinator/runs/${runId}`, { signal })
    return validateCoordinatorRun(data)
  },
  async runAnalysis(payload, signal) {
    const { data } = await api.post('/company/coordinator/run', payload, { signal, timeout: 60000 })
    return validateCoordinatorRun(data)
  },
  async reweight(runId, weights, signal) {
    const { data } = await api.patch(`/company/coordinator/runs/${runId}/reweight`, weights, { signal })
    return validateCoordinatorRun(data)
  },
  async getWarehouseRequestRun(requestId, signal) {
    const { data } = await api.get(`/warehouse/coordinator/requests/${requestId}`, { signal })
    return {
      default_weights: data?.default_weights || DEFAULT_WEIGHTS,
      run: data?.run ? validateCoordinatorRun(data.run) : null,
    }
  },
  async runWarehouseRequest(requestId, weights, signal) {
    const { data } = await api.post(`/warehouse/coordinator/requests/${requestId}/run`, weights || null, { signal, timeout: 60000 })
    return validateCoordinatorRun(data)
  },
}
