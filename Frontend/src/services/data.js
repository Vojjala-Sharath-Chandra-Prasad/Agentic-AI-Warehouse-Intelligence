import api from './api'

export const dataApi = {
  list: (dataset, signal) => api.get(`/warehouse/data/${dataset}`, { signal }),
  overview: signal => api.get('/warehouse/data/geographic/overview', { signal }),
  create: (dataset, payload) => api.post(`/warehouse/data/${dataset}`, payload),
  update: (dataset, id, version, payload) =>
    api.put(`/warehouse/data/${dataset}/${id}`, payload, { params: { version } }),
  remove: (dataset, id) => api.delete(`/warehouse/data/${dataset}/${id}`),
  previewUpload: (dataset, file, onProgress) => {
    const form = new FormData()
    form.append('file', file)
    return api.post(`/warehouse/data/${dataset}/preview`, form, {
      headers: { 'Content-Type': undefined },
      timeout: 30000,
      onUploadProgress: event => {
        if (!onProgress || !event.total) return
        onProgress(Math.min(100, Math.round((event.loaded / event.total) * 100)))
      },
    })
  },
  importRows: (dataset, payload) =>
    api.post(`/warehouse/data/${dataset}/import`, payload, { timeout: 30000 }),
}
