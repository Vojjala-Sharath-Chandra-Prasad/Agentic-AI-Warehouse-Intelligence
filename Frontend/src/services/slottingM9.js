import api from './api'

export const slottingM9Api = {
  // Floor Layout Hierarchy
  getLayout: warehouseId => api.get(`/warehouses/${warehouseId}/layout`).then(r => r.data),
  createLayout: (warehouseId, data) => api.post(`/warehouses/${warehouseId}/layout`, data).then(r => r.data),
  updateLayout: (warehouseId, data) => api.patch(`/warehouses/${warehouseId}/layout`, data).then(r => r.data),
  listZones: warehouseId => api.get(`/warehouses/${warehouseId}/zones`).then(r => r.data),
  createZone: (warehouseId, data) => api.post(`/warehouses/${warehouseId}/zones`, data).then(r => r.data),
  createAisle: (warehouseId, data) => api.post(`/warehouses/${warehouseId}/aisles`, data).then(r => r.data),
  createRack: (warehouseId, data) => api.post(`/warehouses/${warehouseId}/racks`, data).then(r => r.data),
  createShelf: (warehouseId, data) => api.post(`/warehouses/${warehouseId}/shelves`, data).then(r => r.data),

  // Storage Locations & Assignments
  listStorageLocations: (warehouseId, params = {}) =>
    api.get(`/warehouses/${warehouseId}/storage-locations`, { params }).then(r => r.data),
  createStorageLocation: data => api.post('/storage-locations', data).then(r => r.data),
  getStorageLocation: id => api.get(`/storage-locations/${id}`).then(r => r.data),
  updateStorageLocation: (id, data) => api.patch(`/storage-locations/${id}`, data).then(r => r.data),
  deleteStorageLocation: id => api.delete(`/storage-locations/${id}`).then(r => r.data),
  listAssignments: (params = {}) => api.get('/storage-assignments', { params }).then(r => r.data),
  createAssignment: data => api.post('/storage-assignments', data).then(r => r.data),

  // Optimization & Slotting Agent
  seedSample: warehouseId =>
    api.post('/optimization/slotting/seed-sample', null, { params: warehouseId ? { warehouse_id: warehouseId } : {} }).then(r => r.data),
  runSlotting: data => api.post('/optimization/slotting/run', data).then(r => r.data),
  listRuns: (params = {}) => api.get('/optimization/runs', { params }).then(r => r.data),
  getRun: runId => api.get(`/optimization/runs/${runId}`).then(r => r.data),
  getRunRecommendations: (runId, params = {}) =>
    api.get(`/optimization/runs/${runId}/recommendations`, { params }).then(r => r.data),
  getRunMetrics: runId => api.get(`/optimization/runs/${runId}/metrics`).then(r => r.data),
  acceptRecommendation: recId => api.post(`/optimization/recommendations/${recId}/accept`).then(r => r.data),
  rejectRecommendation: (recId, reason) =>
    api.post(`/optimization/recommendations/${recId}/reject`, { reason }).then(r => r.data),
  listMovementTasks: (params = {}) => api.get('/optimization/movement-tasks', { params }).then(r => r.data),
  completeMovementTask: (taskId, data) =>
    api.post(`/optimization/movement-tasks/${taskId}/complete`, data || {}).then(r => r.data),
}
