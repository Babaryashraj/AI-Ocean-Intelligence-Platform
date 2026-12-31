import { apiClient, ensureEndpointConfigured } from './apiClient.js';

/**
 * Module 7: Vessel Monitoring & Historical Fishing Activity Service
 * Verified FastAPI routes in ai_service/routers/vessels_router.py
 * NOTE: Serves Global Fishing Watch historical events (NOT live AIS tracking).
 */
export const VESSEL_ENDPOINTS = {
  health: '/api/v1/vessels/health',
  fishingActivity: '/api/v1/vessels/fishing-activity',
  snapshot: '/api/v1/vessels/snapshot',
  historySample: '/api/v1/vessels/history-sample',
};

export const vesselsService = {
  moduleName: 'Vessel Monitoring',
  endpoints: {
    summary: VESSEL_ENDPOINTS.health,
    list: VESSEL_ENDPOINTS.fishingActivity,
    detail: null,
    analyze: VESSEL_ENDPOINTS.fishingActivity,
    snapshot: VESSEL_ENDPOINTS.snapshot,
  },
  isConfigured: true,

  async getHealth(config = {}) {
    ensureEndpointConfigured(this.moduleName, VESSEL_ENDPOINTS.health, 'health');
    const response = await apiClient.get(VESSEL_ENDPOINTS.health, config);
    return response.data;
  },

  async getFishingActivity(params = {}, config = {}) {
    ensureEndpointConfigured(this.moduleName, VESSEL_ENDPOINTS.fishingActivity, 'fishing activity');
    const response = await apiClient.get(VESSEL_ENDPOINTS.fishingActivity, { params, ...config });
    return response.data;
  },

  async getSnapshot(params = {}, config = {}) {
    ensureEndpointConfigured(this.moduleName, VESSEL_ENDPOINTS.snapshot, 'snapshot');
    const response = await apiClient.get(VESSEL_ENDPOINTS.snapshot, { params, ...config });
    return response.data;
  },

  async getHistorySample(config = {}) {
    ensureEndpointConfigured(this.moduleName, VESSEL_ENDPOINTS.historySample, 'sample history');
    const response = await apiClient.get(VESSEL_ENDPOINTS.historySample, config);
    return response.data;
  },

  async getSummary(config = {}) {
    return this.getHealth(config);
  },

  async listRecords(params = {}, config = {}) {
    if (params?.start_date && params?.end_date) {
      return this.getFishingActivity(params, config);
    }
    return this.getSnapshot(params, config);
  },

  async submitAnalysis(params = {}, config = {}) {
    if (params?.start_date && params?.end_date) {
      return this.getFishingActivity(params, config);
    }
    return this.getSnapshot({ flag: params?.flag || undefined }, config);
  },
};
