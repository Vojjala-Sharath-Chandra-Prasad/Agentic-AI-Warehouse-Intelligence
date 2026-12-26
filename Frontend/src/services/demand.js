import api from './api'

const quantity = value => Number.isFinite(value) && value >= 0
const optional = value => value === null || quantity(value)
const date = value => typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value) &&
  Number.isFinite(Date.parse(value)) && new Date(value).toISOString().startsWith(value)
const label = value => typeof value === 'string' && value.trim().length > 0
const count = value => Number.isSafeInteger(value) && value >= 0
const dayMs = 86400000
const dailySeries = (rows, end) => rows.every((row, index) => date(row?.date) &&
  Date.parse(row.date) === Date.parse(end) - (rows.length - 1 - index) * dayMs)

export async function loadDemand(period, horizon, signal) {
  const { data } = await api.get('/warehouse/demand-forecast', {
    params: { period, horizon }, signal,
  })
  const ready = data?.status === 'Ready'
  const prediction = value => ready ? quantity(value) : value === null
  const validSummary = item => label(item?.name) && count(item.quantity) &&
    count(item.orders) && prediction(item.predicted)
  if (data?.period !== period || data.horizon !== Number(horizon) ||
      (ready ? data.reason !== null : data.status !== 'Insufficient history' || !label(data.reason)) ||
      ![data.start, data.end, data.forecast_start, data.forecast_end].every(date) ||
      data.start > data.end || Date.parse(data.forecast_start) !== Date.parse(data.end) + dayMs ||
      Date.parse(data.forecast_end) !== Date.parse(data.end) + data.horizon * dayMs ||
      ![data.orders, data.quantity, data.training_days].every(count) ||
      !prediction(data.predicted) || !optional(data.previous_quantity) || !label(data.model) ||
      !(data.interval === null || label(data.interval)) ||
      ![data.history, data.future, data.products, data.rows, data.regions].every(Array.isArray) ||
      data.history.length !== data.training_days || !dailySeries(data.history, data.end) ||
      (data.history.length && data.history[0].date < data.start) ||
      !dailySeries(data.future, data.forecast_end) ||
      (ready && (!data.orders || data.training_days < 7)) ||
      data.future.length !== (ready ? data.horizon : 0) ||
      !data.history.every(row => date(row.date) && quantity(row.actual) && optional(row.predicted)) ||
      !data.future.every(row => date(row.date) && quantity(row.predicted) &&
        (data.interval ? quantity(row.lower) && quantity(row.upper) && row.lower <= row.predicted &&
          row.predicted <= row.upper : row.lower === null && row.upper === null)) ||
      !data.products.every(validSummary) ||
      !data.regions.every(row => validSummary(row) && optional(row.score) && row.score <= 100 &&
        (row.category === null || label(row.category))) ||
      !data.rows.every(row => label(row.product) && label(row.region) && label(row.trend) &&
        (row.category === null || label(row.category)) && quantity(row.quantity) && prediction(row.predicted)) ||
      (data.orders ? !validSummary(data.highest) || !validSummary(data.frequent) :
        data.highest !== null || data.frequent !== null)) {
    throw new Error('Invalid demand response')
  }
  return data
}
