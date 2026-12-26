import api from './api'

export function apiErrorMessage(err, fallback = 'Request failed.') {
  const detail = err?.response?.data?.detail
  if (typeof detail === 'string' && detail.trim()) return detail
  if (Array.isArray(detail) && detail.length) {
    const first = detail[0]
    if (typeof first === 'string') return first
    if (first?.msg) return String(first.msg)
  }
  return fallback
}

export const inventoryM8Api = {
  // Products (Warehouse)
  listProducts: (params = {}) => api.get('/products', { params }).then(r => r.data),
  createProduct: data => api.post('/products', data).then(r => r.data),
  updateProduct: (id, data) => api.patch(`/products/${id}`, data).then(r => r.data),
  deleteProduct: id => api.delete(`/products/${id}`).then(r => r.data),

  // Inventory (Warehouse & Company read-only)
  listInventory: (params = {}) => api.get('/inventory', { params }).then(r => r.data),
  inventorySummary: (params = {}) => api.get('/inventory/summary', { params }).then(r => r.data),
  lowStock: () => api.get('/inventory/low-stock').then(r => r.data),
  outOfStock: () => api.get('/inventory/out-of-stock').then(r => r.data),
  getInventoryItem: id => api.get(`/inventory/${id}`).then(r => r.data),
  inventoryAnalytics: () => api.get('/inventory/analytics').then(r => r.data),

  // Stock Transactions & Alerts (Warehouse)
  stockIn: data => api.post('/inventory/stock-in', data).then(r => r.data),
  stockOut: data => api.post('/inventory/stock-out', data).then(r => r.data),
  adjustStock: data => api.post('/inventory/adjustments', data).then(r => r.data),
  listTransactions: (params = {}) => api.get('/inventory/transactions', { params }).then(r => r.data),
  listAlerts: (params = {}) => api.get('/inventory/alerts', { params }).then(r => r.data),
  seedSample: () => api.post('/inventory/seed-sample').then(r => r.data),

  // Inventory Management Agent (Warehouse)
  analyzeInventory: () => api.post('/agents/inventory/analyze').then(r => r.data),
  inventoryRecommendations: () => api.get('/agents/inventory/recommendations').then(r => r.data),

  // Suppliers & Catalog
  supplierDashboard: () => api.get('/supplier/dashboard').then(r => r.data),
  supplierTransactions: () => api.get('/supplier/transactions').then(r => r.data),
  listSuppliers: () => api.get('/suppliers').then(r => r.data),
  listSupplierProducts: supplierId => api.get(`/suppliers/${supplierId}/products`).then(r => r.data),
  getMyCatalog: () => api.get('/supplier/catalog').then(r => r.data),
  addCatalogItem: data => api.post('/supplier/catalog', data).then(r => r.data),
  updateCatalogItem: (id, data) => api.patch(`/supplier/catalog/${id}`, data).then(r => r.data),

  // Purchase Requests & Receipt Confirmation
  listPurchaseRequests: (params = {}) => api.get('/purchase-requests', { params }).then(r => r.data),
  acceptRequest: id => api.post(`/purchase-requests/${id}/accept`).then(r => r.data),
  rejectRequest: (id, remarks) => api.post(`/purchase-requests/${id}/reject`, { remarks }).then(r => r.data),
  dispatchRequest: (id, data) => api.post(`/purchase-requests/${id}/dispatch`, data || {}).then(r => r.data),
  receiveDelivery: (id, data) => api.post(`/purchase-requests/${id}/receive`, data || {}).then(r => r.data),
}
