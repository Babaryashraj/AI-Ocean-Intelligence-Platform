import { apiClient, ensureEndpointConfigured } from './apiClient.js';

/**
 * Module 8: Illegal Fishing Risk Screening Service
 * Verified FastAPI routes:
 * - models/illegal_fishing/illegal_fishing_routes.py
 * - models/illegal_fishing/illegal_fishing_persistence_routes.py
 * - ai_service/routers/illegal_fishing_router.py
 */
export const ILLEGAL_FISHING_ENDPOINTS = {
  health: '/api/v1/illegal-fishing/health',
  analyze: '/api/v1/illegal-fishing/analyze',
  save: '/api/v1/illegal-fishing/save',
  history: '/api/v1/illegal-fishing/history',
  snapshot: '/api/v1/illegal-fishing/assessments-snapshot',
  mpaReference: '/api/v1/illegal-fishing/mpa-reference',
};

export const illegalFishingService = {
  moduleName: 'Illegal Fishing Risk Screening',
  endpoints: {
    summary: ILLEGAL_FISHING_ENDPOINTS.health,
    list: ILLEGAL_FISHING_ENDPOINTS.snapshot,
    detail: null,
    analyze: ILLEGAL_FISHING_ENDPOINTS.analyze,
    save: ILLEGAL_FISHING_ENDPOINTS.save,
    history: ILLEGAL_FISHING_ENDPOINTS.history,
    mpaReference: ILLEGAL_FISHING_ENDPOINTS.mpaReference,
  },
  isConfigured: true,

  async getHealth(config = {}) {
    ensureEndpointConfigured(this.moduleName, ILLEGAL_FISHING_ENDPOINTS.health, 'health');
    const response = await apiClient.get(ILLEGAL_FISHING_ENDPOINTS.health, config);
    return response.data;
  },

  async getAssessmentsSnapshot(config = {}) {
    ensureEndpointConfigured(this.moduleName, ILLEGAL_FISHING_ENDPOINTS.snapshot, 'assessments snapshot');
    const response = await apiClient.get(ILLEGAL_FISHING_ENDPOINTS.snapshot, config);
    return response.data;
  },

  async analyzeEvents(events, config = {}) {
    ensureEndpointConfigured(this.moduleName, ILLEGAL_FISHING_ENDPOINTS.analyze, 'analyze');
    const response = await apiClient.post(ILLEGAL_FISHING_ENDPOINTS.analyze, { events }, config);
    return response.data;
  },

  async saveAssessments(events, config = {}) {
    ensureEndpointConfigured(this.moduleName, ILLEGAL_FISHING_ENDPOINTS.save, 'save');
    const response = await apiClient.post(ILLEGAL_FISHING_ENDPOINTS.save, { events }, config);
    return response.data;
  },

  async getHistory(params = {}, config = {}) {
    ensureEndpointConfigured(this.moduleName, ILLEGAL_FISHING_ENDPOINTS.history, 'history');
    const response = await apiClient.get(ILLEGAL_FISHING_ENDPOINTS.history, { params, ...config });
    return response.data;
  },

  async searchMpaReference(params = {}, config = {}) {
    ensureEndpointConfigured(this.moduleName, ILLEGAL_FISHING_ENDPOINTS.mpaReference, 'MPA reference');
    const response = await apiClient.get(ILLEGAL_FISHING_ENDPOINTS.mpaReference, { params, ...config });
    return response.data;
  },

  async getSummary(config = {}) {
    return this.getHealth(config);
  },

  async listRecords(params = {}, config = {}) {
    return this.getAssessmentsSnapshot(config);
  },

  async submitAnalysis(payload, config = {}) {
    const events = Array.isArray(payload) ? payload : payload?.events;
    if (Array.isArray(events) && events.length > 0) {
      return this.analyzeEvents(events, config);
    }
    return this.getAssessmentsSnapshot(config);
  },
};
