import api, { cacheable } from './core'

export const albumsApi = {
  getAll: cacheable((params = {}, options = {}) => api.get('/albums', { params, ...options })),
  getGlobal: cacheable((params = {}, options = {}) => api.get('/albums/global', { params, ...options })),
  getOne: cacheable((id, options = {}) => api.get(`/albums/${id}`, options)),
  resolve: (params = {}, options = {}) => api.get('/albums/resolve', { params, ...options }),
  autoDraft: (payload) => api.post('/albums/auto-draft', payload),
  create: (payload) => api.post('/albums', payload),
  update: (id, payload) => api.patch(`/albums/${id}`, payload),
  remove: (id) => api.delete(`/albums/${id}`),
  uploadCover: (id, formData) => api.post(`/albums/${id}/cover`, formData, {
    headers: { 'Content-Type': 'multipart/form-data' }
  }),
  toggleVote: (id) => api.post(`/albums/${id}/vote`),
  fork: (id) => api.post(`/albums/${id}/fork`),
  openGhostFromDeezer: (payload) => api.post('/albums/ghost/from-deezer', payload),
  discoverGhosts: (payload) => api.post('/albums/ghost/discover', payload),
  getSlotCandidates: (id, params = {}) => api.get(`/albums/${id}/slot-candidates`, { params }),
  bindSlot: (id, payload) => api.post(`/albums/${id}/slots/bind`, payload),
  addSlot: (id, payload) => api.post(`/albums/${id}/slots/add`, payload),
  // Bypass cache when shuffle is requested to get fresh random order
  // Add timestamp to ensure truly random results on every call
  getIds: (id, params = {}) => api.get(`/albums/${id}/ids`, { 
    params: params.shuffle 
      ? { ...params, _t: Date.now() }  // Add timestamp to bypass any caching
      : params, 
    bypassCache: params.shuffle === true 
  }),
}
