import api from './api'

export const companyApi = {
  requests: signal => api.get('/company/planning-requests', { signal }),
  nearbyServices: signal => api.get('/company/nearby-services', { signal }),
  submit: request => api.post('/company/planning-requests', request),
  respond: (id, status) => api.patch('/company/proposals/' + id, { status }),

  // Company Operations Modules (Inventory, Order History, Analytics, Suppliers, Warehouses)
  inventory: (params = {}, signal) => api.get('/company/inventory', { params, signal }),
  createInventory: payload => api.post('/company/inventory', payload),
  updateInventory: (id, payload) => api.patch('/company/inventory/' + id, payload),

  orders: (params = {}, signal) => api.get('/company/orders', { params, signal }),
  createPurchaseRequest: payload => api.post('/company/purchase-requests', payload),
  receiveOrder: requestId => api.post(`/company/orders/${requestId}/receive`),

  analytics: (params = {}, signal) => api.get('/company/analytics', { params, signal }),

  suppliers: (params = {}, signal) => api.get('/company/suppliers', { params, signal }),
  createSupplier: payload => api.post('/company/suppliers', payload),
  updateSupplier: (id, payload) => api.patch('/company/suppliers/' + id, payload),

  warehouses: (params = {}, signal) => api.get('/company/warehouses', { params, signal }),
}
