import api from './api'

export const platformM10Api = {
  // Unified Agent Execution Management
  listAgentRuns: (params = {}) => api.get('/agents/runs', { params }).then(r => r.data),
  getAgentRun: runId => api.get(`/agents/runs/${runId}`).then(r => r.data),
  getAgentSummary: () => api.get('/agents/summary').then(r => r.data),

  // Unified Report Generation (JSON / CSV / PDF)
  listReportsCatalog: () => api.get('/reports/catalog').then(r => r.data),
  getReport: reportKey => api.get(`/reports/${reportKey}`).then(r => r.data),
  exportUrl: (reportKey, format) => `${api.defaults.baseURL.replace(/\/$/, '')}/reports/${reportKey}/export?format=${format}`,
}
