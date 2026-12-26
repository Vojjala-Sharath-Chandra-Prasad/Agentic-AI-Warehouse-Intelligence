import api from './api'

const paths = {
  facilities: '/warehouse/facilities',
  inventory: '/warehouse/inventory',
  suppliers: '/warehouse/suppliers',
  requests: '/warehouse/planning-requests',
}

export const warehouseApi = {
  dashboard: signal => api.get('/warehouse/dashboard', { signal }),
  save: (page, values, row) => row?.id
    ? api.put(paths[page] + '/' + row.id, values, { params: { version: row.version } })
    : api.post(paths[page], values),
  changeStatus: (id, status) => api.patch(paths.requests + '/' + id, { status }),
  analyze: (id, data) => api.post(paths.requests + '/' + id + '/analysis', data, { timeout: 30000 }),
  publish: (id, revision) => api.post(paths.requests + '/' + id + '/publish', null, { params: { revision } }),
  markRead: through => api.patch('/warehouse/notifications/read', { through }),
}
