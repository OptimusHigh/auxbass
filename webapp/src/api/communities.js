import api, { nonCacheable } from './core'

export const communitiesApi = {
  list: (params = {}) => api.get('/communities', { params, bypassCache: true }),
  getFeed: (params = {}) => api.get('/communities/feed', { params, bypassCache: true }),
  getDetail: (slugOrId) => api.get(`/communities/${encodeURIComponent(slugOrId)}`, { bypassCache: true }),
  update: nonCacheable((slugOrId, data) => api.patch(`/communities/${encodeURIComponent(slugOrId)}`, data)),
  refreshInfo: nonCacheable((slugOrId) => api.post(`/communities/${encodeURIComponent(slugOrId)}/refresh-info`)),
  follow: nonCacheable((slugOrId) => api.post(`/communities/${encodeURIComponent(slugOrId)}/follow`)),
  unfollow: nonCacheable((slugOrId) => api.post(`/communities/${encodeURIComponent(slugOrId)}/unfollow`)),
  getPosts: (slugOrId, params = {}) => api.get(`/communities/${encodeURIComponent(slugOrId)}/posts`, { params, bypassCache: true }),
  togglePostLike: nonCacheable((postId) => api.post(`/communities/posts/${postId}/like`)),
  deletePost: nonCacheable((postId) => api.delete(`/communities/posts/${postId}`)),
  getTracks: (slugOrId, params = {}) => api.get(`/communities/${encodeURIComponent(slugOrId)}/tracks`, { params, bypassCache: true }),
  getTrackIds: (slugOrId) => api.get(`/communities/${encodeURIComponent(slugOrId)}/track-ids`, { bypassCache: true }),
  getAlbums: (slugOrId) => api.get(`/communities/${encodeURIComponent(slugOrId)}/albums`, { bypassCache: true }),
  importExport: nonCacheable((slugOrId, files) => {
    const formData = new FormData()
    for (const file of files) {
      formData.append('files', file)
    }
    return api.post(`/communities/${encodeURIComponent(slugOrId)}/import-export`, formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 120000,
    })
  }),
  getImportStatus: (slugOrId) => api.get(`/communities/${encodeURIComponent(slugOrId)}/import-status`, { bypassCache: true }),
}
