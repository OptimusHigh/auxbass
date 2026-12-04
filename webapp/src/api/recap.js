import api from './core'

export const recapApi = {
  getYearlyRecap: (year = 2026) => api.get('/recap', { params: { year } }),
}
