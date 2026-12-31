import { apiClient, ensureEndpointConfigured } from './apiClient.js';

/**
 * Detection & Assessment History Service
 * Connects to the verified MongoDB-backed illegal-fishing history endpoint
 * (`GET /api/v1/illegal-fishing/history`). Cross-module history endpoints are
 * not yet implemented in FastAPI.
 */
export const HISTORY_ENDPOINT = '/api/v1/illegal-fishing/history';

export const historyService = {
  moduleName: 'Detection and Assessment History',
  endpoints: {
    summary: null,
    list: HISTORY_ENDPOINT,
    detail: null,
  },
  isConfigured: true,

  async listRecords(params = {}, config = {}) {
    ensureEndpointConfigured(this.moduleName, HISTORY_ENDPOINT, 'history list');
    const response = await apiClient.get(HISTORY_ENDPOINT, {
      params: {
        page: params.page || 1,
        page_size: params.page_size || 20,
      },
      ...config,
    });
    return response.data;
  },
};
