import { apiClient, ensureEndpointConfigured } from './apiClient.js';

/**
 * Dashboard Summary Service
 * Wired to verified FastAPI routes:
 * - GET /api/health (live model/router readiness)
 * - GET /api/v1/dashboard/summary (honest counts, MongoDB & Gemini readiness, snapshot metadata)
 * - GET /api/v1/vessels/snapshot (saved historical activity)
 */
export const dashboardService = {
  moduleName: 'Dashboard Overview',
  endpoints: {
    summary: '/api/health',
    overview: '/api/v1/dashboard/summary',
    list: '/api/v1/vessels/snapshot',
    detail: null,
    analyze: null,
  },
  isConfigured: true,

  async getSummary(params = {}, config = {}) {
    ensureEndpointConfigured(this.moduleName, this.endpoints.summary, 'summary');
    const response = await apiClient.get(this.endpoints.summary, { params, ...config });
    return response.data;
  },

  async getOverview(config = {}) {
    ensureEndpointConfigured(this.moduleName, this.endpoints.overview, 'overview');
    const response = await apiClient.get(this.endpoints.overview, config);
    return response.data;
  },

  async listRecords(params = {}, config = {}) {
    ensureEndpointConfigured(this.moduleName, this.endpoints.list, 'recent activity');
    const response = await apiClient.get(this.endpoints.list, { params, ...config });
    return response.data;
  },
};
