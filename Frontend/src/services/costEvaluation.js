import api from './api'

const path = '/warehouse/cost-evaluation'

const hasText = value => typeof value === 'string' && value.trim().length > 0
const num = value => typeof value === 'number' && Number.isFinite(value) && value >= 0
const optNum = value => value === null || num(value)

export async function loadCostEvaluation(targetAreaM2 = 5000, signal) {
  const { data } = await api.get(path, {
    params: { target_area_m2: String(targetAreaM2) },
    signal,
  })
  return validateCostEvaluation(data)
}

export function validateCostEvaluation(data) {
  const { summary, sites } = data ?? {}
  if (!data || !['Ready', 'Partial', 'Needs data'].includes(data.status) ||
      (data.reason !== null && !hasText(data.reason)) ||
      !Number.isInteger(data.target_area_m2) || data.target_area_m2 <= 0 ||
      !hasText(data.currency) || !hasText(data.method) ||
      !summary || !Number.isInteger(summary.evaluated_count) || !Number.isInteger(summary.total_candidates) ||
      !optNum(summary.avg_land_cost_inr_sqm) || !optNum(summary.avg_rental_cost_inr_sqm_month) ||
      !Array.isArray(sites)) {
    throw new Error('Invalid cost evaluation response')
  }
  const low = summary.lowest_cost_location
  const best = summary.highest_suitability_location
  if ((low !== null && (!Number.isInteger(low?.candidate_id) || !hasText(low.candidate_name) || !num(low.establishment_cost_inr))) ||
      (best !== null && (!Number.isInteger(best?.candidate_id) || !hasText(best.candidate_name) || !num(best.suitability_score)))) {
    throw new Error('Invalid cost evaluation summary')
  }
  if (!sites.every(s => Number.isInteger(s?.candidate_id) && hasText(s.candidate_name) && hasText(s.city) &&
      hasText(s.land_availability) && hasText(s.evaluation_status) &&
      optNum(s.land_area_m2) && optNum(s.land_price_inr_sqm) && optNum(s.rental_cost_inr_sqm_month) &&
      optNum(s.monthly_rental_cost_inr) && optNum(s.establishment_cost_inr) && optNum(s.operating_cost_inr) &&
      optNum(s.cost_score) && optNum(s.area_score) && optNum(s.connectivity_score) &&
      optNum(s.market_score) && optNum(s.suitability_score))) {
    throw new Error('Invalid candidate cost evaluation metrics')
  }
  return data
}
